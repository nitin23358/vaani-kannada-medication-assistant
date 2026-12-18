"""FastAPI application. All public speech routes resolve stored, server-checked text."""
import asyncio
import json
import logging
import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from app import local_env

local_env.load()

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field

from app.schemas import Contract, PipelineResponse, ProcessRequest, SafetyCheckResult
from app.services.amr_engine import amr_guidance, speakable
from app.services.benchmark import SUITES, run_benchmark
from app.services.document_instructions import looks_like_document
from app.services.corpus_evaluation import compare_note, extraction_metrics
from app.services.fhir_mapper import abdm_bundle, build_dosage, build_medication_request, detected_issue
from app.services import study_service as study
from app.services.n2c2_service import ensure_corpus, list_samples
from app.services.nlp_pipeline import extract, glossary, simplify
from app.services.safety_checker import (CLINICAL, SEMANTIC, check, difference, inject,
                                         nli_agrees, same, source_facts)
from app.services.translator import translate
from app.services import tts_service as tts
from app.store import Store
from app import accounts, uploads
from app.accounts import owner



def _start_warm_up():
    """Load the voice and IndicTrans2 in ONE background thread, one after the other.

    transformers imports lazily; two threads importing it at the same moment can raise
    ImportError, so the heavy imports are done once here before anything else uses them.
    """
    import threading
    from app.services import kannada_voice
    from app.services.amr_engine import MESSAGES

    try:
        fixed = [m["kannada"] for m in json.loads(MESSAGES.read_text(encoding="utf-8"))["messages"] if m.get("kannada")]
    except (OSError, ValueError, KeyError):
        fixed = []
    model_dir = os.getenv("INDICTRANS2_MODEL_DIR")

    log = logging.getLogger(__name__)
    try:  # synchronous, before the server accepts requests
        import transformers  # noqa: F401
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer, VitsModel  # noqa: F401
    except Exception as exc:  # noqa: BLE001
        log.warning("transformers import failed (%s)", type(exc).__name__)

    def run():
        with _WARM_LOCK:
            if model_dir and (Path(model_dir) / "model.safetensors").is_file():
                from app.services import translator as _translator
                try:
                    with _translator._MODEL_LOCK:
                        _translator._load_model(model_dir)
                except Exception as exc:  # noqa: BLE001 - translation then falls back offline
                    log.warning("IndicTrans2 warm-up failed (%s: %s)", type(exc).__name__, exc)
        kannada_voice.warm_up(fixed)

    threading.Thread(target=run, name="model-warmup", daemon=True).start()


_WARM_LOCK = __import__("threading").Lock()


@asynccontextmanager
async def lifespan(app):
    directory = Path(os.getenv("CM_RUNTIME_DIR", str(Path(__file__).resolve().parents[1] / "runtime")))
    app.state.store = Store(directory)
    try:
        ensure_corpus()
    except FileNotFoundError:
        pass
    app.state.auth_limit = accounts.AttemptLimit()
    app.state.scan_voice_slot = asyncio.Lock()
    if os.getenv("CM_TTS_WARMUP", "1") != "0":
        _start_warm_up()
    try:
        yield
    finally:
        app.state.store.engine.dispose()


app = FastAPI(
    title="Kannada Medication Instruction Assistant",
    description="Group 23 research workspace for translation checks, recorded speech and AMR awareness.",
    version="1.0.0",
    lifespan=lifespan,
)


app.include_router(accounts.router)
app.include_router(uploads.router)


@app.middleware("http")
async def private_responses(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "private, no-store"
    return response


def wire(item: PipelineResponse):
    body = item.model_dump(by_alias=True)
    # Preserve nullable API slots while serializing FHIR without null primitives.
    for key in ("dosage_preview", "fhir_medication_request"):
        model = getattr(item, key)
        if model is not None:
            body[key] = model.model_dump(by_alias=True, exclude_none=True)
    return body


@app.get("/api/session")
def session(_identity: str = Depends(owner)):
    return {"mode":os.getenv("CM_AUDIO_MODE", "research"), "scope":"local research workspace"}


class Invalidation(Contract):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")


@app.post("/api/invalidate")
def invalidate(payload: Invalidation, request: Request, identity: str = Depends(owner)):
    return {"invalidated":request.app.state.store.invalidate(identity, payload.id)}


@app.get("/api/n2c2-samples")
def samples(split: Literal["train","test"] = "test", offset: int = Query(0, ge=0),
            limit: int = Query(5, ge=1, le=50)):
    batch = list_samples(split, offset, limit)
    batch["items"] = [compare_note(note) for note in batch["items"]]
    return batch


@app.get("/api/n2c2-metrics")
def corpus_metrics():
    return extraction_metrics()


@app.post("/api/run-benchmark")
def benchmark(request: Request, suite: Literal["adversarial","indictrans2","template"] = "adversarial"):
    try:
        report = run_benchmark(suite)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    request.app.state.store.log_benchmark(suite, report)
    return report


@app.get("/api/benchmark-runs")
def benchmark_runs(request: Request, limit: int = Query(10, ge=1, le=50)):
    return {"suites": SUITES, "runs": request.app.state.store.benchmark_history(limit)}


DATA_DIR = Path(__file__).resolve().parents[2] / "data"


@app.get("/api/glossary")
def glossary_terms(q: str = Query("", max_length=80), category: str = Query("", max_length=20)):
    entries = list(glossary().values())
    needle = q.strip().casefold()
    rows = [e for e in entries if (not category or e["category"] == category) and
            (not needle or needle in e["english"].casefold() or needle in e["kannada"])]
    counts = {}
    for entry in entries:
        counts[entry["category"]] = counts.get(entry["category"], 0) + 1
    return {"total": len(entries), "categories": counts, "count": len(rows), "items": rows}


def _corpus():
    return json.loads((DATA_DIR / "bilingual_corpus_500.json").read_text(encoding="utf-8"))


@app.get("/api/bilingual-corpus")
def bilingual_corpus(q: str = Query("", max_length=80), offset: int = Query(0, ge=0),
                     limit: int = Query(25, ge=1, le=100), category: str = Query("", max_length=10)):
    body = _corpus()
    needle = q.strip().casefold()
    rows = [i for i in body["items"] if (not needle or needle in i["english"].casefold()
            or needle in i["kannada_everyday"] or needle in i["kannada_formal"])
            and (not category or (i["aware_category"] or "none") == category)]
    return {"total": body["count"], "count": len(rows), "provenance": body["provenance"],
            "items": rows[offset:offset + limit]}


@app.get("/api/detected-issues")
def issues(request: Request, identity: str = Depends(owner), limit: int = Query(50, ge=1, le=200)):
    return {"items": request.app.state.store.issues(identity, limit)}


def public_amr(rx, stored):
    if not stored:
        return None
    current = amr_guidance(rx)
    if (speakable(current) and
            current.get("message_sha256") == stored.get("message_sha256") and stored.get("audio_url")):
        current["audio_url"] = stored["audio_url"]
    return current


def asset_row(clip, text, purpose):
    return dict(purpose=purpose, text_hash=tts.digest(text), audio_hash=tts.digest(clip.data),
                data=clip.data, media=clip.media_type, provider=clip.provider)


def english_preflight(rx, simplified):
    """The translator never receives a rewrite that has changed the original facts."""
    if rx.unresolved:
        return check(rx, simplified, "")
    reread = extract(simplified)
    facts = source_facts(rx)
    errors = [difference(slot, facts[slot], getattr(reread,slot), "simplification")
              for slot in (*CLINICAL,*SEMANTIC) if not same(slot,facts[slot],getattr(reread,slot))]
    if reread.unresolved:
        errors.append({"field":"coverage","stage":"simplification","message":"; ".join(reread.unresolved)})
    score = 1.
    model_dir = os.getenv("KANNADA_NLI_MODEL_DIR")
    if not errors and model_dir:
        try:
            agreed, score = nli_agrees(rx.raw_text, simplified, model_dir)
        except (ImportError, OSError, ValueError, RuntimeError, StopIteration):
            agreed, score = False, 0.
        if not agreed:
            errors.append({"field":"meaning","stage":"simplification","message":"English entailment unresolved"})
    if errors:
        return SafetyCheckResult(passed=False, risk_level="review" if
            all(e["field"] in {"meaning","coverage"} for e in errors) else "high",
            mismatches=errors, rule_score=0.0, semantic_score=score,
            semantic_method="English pre-translation field and meaning check")
    return None


@app.post("/api/process-prescription", response_model=PipelineResponse)
def process(payload: ProcessRequest, request: Request, response: Response, identity: str = Depends(owner)):
    if looks_like_document(payload.raw_text):
        raise HTTPException(422, "Upload the prescription file to read and save its medicines separately.")
    store = request.app.state.store
    record = uuid.uuid4().hex
    store.reserve(identity, record, payload.raw_text)
    rx = extract(payload.raw_text)
    simplified = simplify(rx)
    formal = everyday = ""
    method = "blocked_before_translation"
    safety = english_preflight(rx, simplified)
    if safety is None:
        formal, everyday, method = translate(rx, simplified)
        everyday = inject(everyday, payload.inject_error)
        safety = check(rx, simplified, everyday)
    if safety.passed and formal != everyday:
        formal_result = check(rx, simplified, formal)
        if not formal_result.passed:
            safety = formal_result
            for mismatch in safety.mismatches:
                mismatch["register"] = "formal"
    dosage = build_dosage(rx, everyday if safety.passed else None)
    order = build_medication_request(rx, dosage, record, demo_context=True)
    if not safety.passed:
        safety.detected_issue_fhir = detected_issue(record, safety.mismatches, has_order=order is not None)
    amr = amr_guidance(rx) if safety.passed else None
    item = PipelineResponse(id=record, original_text=rx.raw_text, simplified_english=simplified,
        kannada_formal=formal if safety.passed else None, kannada_colloquial=everyday if safety.passed else None,
        extracted=rx, fhir_medication_request=order, dosage_preview=dosage, safety_result=safety,
        translation_method=method, amr_guidance=amr, audio_url=None,
        fhir_context=("Synthetic demo patient, requester, date and draft proposal." if order else
                      "Dosage preview only. Identified medication and order context required."),
        audio_status="Safety Check Failed — Ask your pharmacist." if not safety.passed else "Pending synthesis")
    assets = []
    if safety.passed and store.current(identity, record):
        try:
            clip = tts.generate_audio(everyday, safety)
            asset = asset_row(clip, everyday, "instruction")
            assets.append(asset)
            if tts.playback_allowed(asset["text_hash"], asset["audio_hash"], "instruction", clip.provider):
                item.audio_url = f"/api/audio/{record}/instruction"
                prefix = "Research preview" if os.getenv("CM_AUDIO_MODE","research") == "research" else "Reviewed speech"
                item.audio_status = f"{prefix} · {clip.provider}"
            else:
                item.audio_status = "Awaiting exact-recording review"
        except (tts.SpeechUnavailable, tts.SafetyBlockedError):
            item.audio_status = "Audio unavailable — Ask your pharmacist."
        if assets and speakable(amr) and store.current(identity, record):
            try:
                clip = tts.generate_education_audio(rx, amr, safety, everyday)
                asset = asset_row(clip, amr["kannada"], "amr")
                assets.append(asset)
                if item.audio_url and tts.playback_allowed(asset["text_hash"], asset["audio_hash"], "amr", clip.provider):
                    item.amr_guidance["audio_url"] = f"/api/audio/{record}/amr"
            except (tts.SpeechUnavailable, tts.SafetyBlockedError):
                pass
    store.finish(identity, item, assets)
    # JSONResponse preserves FHIR's primitive-extension spelling and omission rules.
    return JSONResponse(wire(item), headers=dict(response.headers))


@app.get("/api/history")
def history(request: Request, identity: str = Depends(owner), limit: int = Query(30, ge=1, le=100)):
    items = []
    for row in request.app.state.store.history(identity, limit):
        item = PipelineResponse.model_validate_json(row["result"])
        if looks_like_document(item.original_text):
            continue
        item.amr_guidance = public_amr(item.extracted, item.amr_guidance)
        if item.id == row["active"] and item.safety_result.passed:
            item.audio_url = None
            if item.amr_guidance:
                item.amr_guidance.pop("audio_url", None)
            for purpose in ("instruction", "amr"):
                asset = request.app.state.store.get_clip(identity, item.id, purpose)
                if not asset:
                    continue
                permitted = authorized_asset(item, asset, purpose)
                if purpose == "instruction":
                    if permitted:
                        item.audio_url = f"/api/audio/{item.id}/instruction"
                        prefix = "Research preview" if os.getenv("CM_AUDIO_MODE","research") == "research" else "Reviewed speech"
                        item.audio_status = f"{prefix} · {asset['provider']}"
                    else:
                        item.audio_status = "Awaiting exact-recording review"
                elif permitted and item.audio_url:
                    item.amr_guidance["audio_url"] = f"/api/audio/{item.id}/amr"
        elif item.id != row["active"]:
            item.audio_url = None
            if item.amr_guidance:
                item.amr_guidance.pop("audio_url", None)
            if item.safety_result.passed:
                item.audio_status = "Superseded by a newer submission"
        items.append({**wire(item), "created_at":row["started"]})
    documents = request.app.state.store.saved_prescriptions(identity, limit)
    for document in documents:
        for page in document["pages"]:
            uploads.add_scan_audio(page["entries"], identity)
    return {"items":items, "documents":documents}


def authorized_asset(item, asset, purpose):
    text = item.kannada_colloquial
    if not item.safety_result.passed or not text or tts.digest(text) != item.safety_result.checked_text_sha256:
        return False
    if purpose == "amr":
        # Always compare against the release actually bound to this stored decision.
        persisted = PipelineResponse.model_validate_json(asset["result"]).amr_guidance
        guidance = amr_guidance(item.extracted)
        if (not persisted or not speakable(guidance)
                or persisted.get("message_sha256") != guidance.get("message_sha256")):
            return False
        text = guidance["kannada"]
    return (tts.digest(text) == asset["text_hash"] and tts.digest(asset["data"]) == asset["audio_hash"]
            and tts.playback_allowed(asset["text_hash"], asset["audio_hash"], purpose, asset["provider"]))


@app.get("/api/audio/{key}/{purpose}")
def audio(key: str, purpose: Literal["instruction","amr"], request: Request, identity: str = Depends(owner)):
    store = request.app.state.store
    asset = store.get_clip(identity, key, purpose)
    if not asset:
        raise HTTPException(404, "Audio unavailable for this session or revision")
    item = PipelineResponse.model_validate_json(asset["result"])
    if purpose == "amr":
        parent = store.get_clip(identity, key, "instruction")
        if not parent or not authorized_asset(item, parent, "instruction"):
            raise HTTPException(423, "Instruction clearance expired")
    if not authorized_asset(item, asset, purpose):
        raise HTTPException(423, "Exact recording has no current clearance")
    return Response(asset["data"], media_type=asset["media"], headers={"Cache-Control":"private, no-store",
                                                                     "X-Content-Type-Options":"nosniff"})


@app.get("/api/providers")
def providers(_identity: str = Depends(owner)):
    """Which translation and speech engines are installed and switched on (no secrets returned)."""
    from app.services import kannada_voice, translator
    import httpx

    it2 = os.getenv("INDICTRANS2_MODEL_DIR")
    it2_ok = bool(it2 and (Path(it2) / "model.safetensors").is_file())
    worker = tts.parler_worker_url()
    parler = {"installed": False, "ready": False}
    if worker:
        try:
            health = httpx.get(worker.rstrip("/") + "/health", timeout=1.5).json()
            parler = {"installed": True, "ready": bool(health.get("ready")), "error": health.get("error")}
        except (httpx.HTTPError, ValueError):
            parler = {"installed": True, "ready": False, "error": "worker not running"}
    bhashini = translator.bhashini_configured()
    return {
        "voice": tts.preferred_voice(), "speaker": tts._parler_speaker(),
        "translation": [
            {"name": translator._model_name(it2) if it2 else "IndicTrans2", "installed": it2_ok, "active": it2_ok},
            {"name": "Bhashini ULCA translation", "installed": bhashini,
             "active": bhashini and os.getenv("CM_ALLOW_NETWORK_TRANSLATION") == "1"},
            {"name": "Offline glossary (fallback)", "installed": True, "active": True},
        ],
        "speech": [
            {"name": "Kannada MMS (offline)", "installed": (kannada_voice.voice_directory() / "model.safetensors").is_file(),
             "active": tts.preferred_voice() == "mms"},
            {"name": f"Indic Parler-TTS · {tts._parler_speaker()}", "installed": parler["installed"],
             "ready": parler["ready"], "active": tts.preferred_voice() == "parler" and parler["ready"],
             "note": parler.get("error")},
            {"name": "Bhashini ULCA TTS", "installed": bhashini,
             "active": tts.preferred_voice() == "bhashini" and bhashini and os.getenv("CM_ALLOW_NETWORK_TTS") == "1"},
        ],
    }


@app.get("/api/fhir-bundle/{record}")
def fhir_bundle(record: str, request: Request, identity: str = Depends(owner)):
    """ABDM Prescription record document Bundle for one of the caller's own records."""
    stored = request.app.state.store.record_result(identity, record)
    if not stored:
        raise HTTPException(404, "No finished record with this id in your workspace")
    return JSONResponse(abdm_bundle(json.loads(stored)))


# ---- Pilot study instruments: H1 comprehension, H3 schedule set-up, H4 AMR awareness ----
class StudyStart(Contract):
    consent: bool
    practice: bool = False


class StudyAnswer(Contract):
    scenario: str = Field(pattern=r"^s[0-9]{1,2}$")
    answers: dict[str, str] = Field(default_factory=dict, max_length=8)
    schedule: list[Literal["morning","afternoon","evening","night"]] = Field(default_factory=list, max_length=4)
    seconds: float | None = Field(default=None, ge=0, le=36000)


class StudyAmrAnswer(Contract):
    phase: Literal["pre","post"]
    answers: dict[str, bool] = Field(default_factory=dict, max_length=8)


def _study_session(request, identity, session_id):
    found = request.app.state.store.study_session(identity, session_id)
    if not found:
        raise HTTPException(404, "Unknown study session")
    return found


@app.post("/api/study/sessions")
def study_start(payload: StudyStart, request: Request, identity: str = Depends(owner)):
    if not payload.consent:
        raise HTTPException(422, "Participant consent is required before the study starts")
    plan = study.new_session_plan()
    session_id = uuid.uuid4().hex
    request.app.state.store.create_study_session(identity, session_id, plan["arm"], payload.practice, plan)
    return {"id": session_id, "arm": plan["arm"], "practice": payload.practice,
            "scenarios": [study.public_scenario(sid, plan["arm"], session_id) for sid in plan["order"]],
            "amr": {"items": [{k: q[k] for k in ("id","english","kannada")} for q in study.AMR_ITEMS],
                    "audio_url": f"/api/study/audio/{session_id}/amr", **_study_amr_text()}}


def _study_amr_text():
    sid = next(k for k in study.SCENARIOS if study.scenario(k)["antibiotic"])
    guidance = amr_guidance(extract(study.SCENARIOS[sid])) or {}
    return {"english": guidance.get("english"), "kannada": guidance.get("kannada"),
            "review_status": guidance.get("review_status")}


@app.post("/api/study/sessions/{session_id}/responses")
def study_answer(session_id: str, payload: StudyAnswer, request: Request, identity: str = Depends(owner)):
    found = _study_session(request, identity, session_id)
    if payload.scenario not in found["plan"]["order"]:
        raise HTTPException(422, "Scenario is not part of this session")
    score = study.score_comprehension(payload.scenario, payload.answers, payload.schedule)
    saved = request.app.state.store.save_study_response(
        session_id, "comprehension", payload.scenario, payload.model_dump(), score)
    return {"saved": saved}


@app.post("/api/study/sessions/{session_id}/amr")
def study_amr(session_id: str, payload: StudyAmrAnswer, request: Request, identity: str = Depends(owner)):
    _study_session(request, identity, session_id)
    score = study.score_amr(payload.answers)
    saved = request.app.state.store.save_study_response(
        session_id, f"amr_{payload.phase}", "amr", payload.model_dump(), score)
    return {"saved": saved}


@app.get("/api/study/results")
def study_results(request: Request, identity: str = Depends(owner)):
    sessions, responses = request.app.state.store.study_data(identity)
    return study.summarize(sessions, responses)


_study_clips: dict[str, "tts.Clip"] = {}


@app.get("/api/study/audio/{session_id}/{item}")
def study_audio(session_id: str, item: str, request: Request, identity: str = Depends(owner)):
    found = _study_session(request, identity, session_id)
    if item != "amr" and item not in found["plan"]["order"]:
        raise HTTPException(404, "Unknown study item")
    if found["arm"] != "kannada_audio" and item != "amr":
        raise HTTPException(403, "This participant's arm reads English text")
    if item not in _study_clips:
        sid = item if item != "amr" else next(k for k in study.SCENARIOS if study.scenario(k)["antibiotic"])
        stimulus = study.scenario(sid)
        try:
            if item == "amr":
                rx = extract(study.SCENARIOS[sid])
                guidance = amr_guidance(rx)
                if not speakable(guidance):
                    raise HTTPException(423, "AMR message is not released for speech")
                clip = tts.generate_education_audio(rx, guidance, stimulus["safety"], stimulus["kannada"])
            else:
                clip = tts.generate_audio(stimulus["kannada"], stimulus["safety"])
        except (tts.SpeechUnavailable, tts.SafetyBlockedError) as exc:
            raise HTTPException(503, "Kannada audio unavailable") from exc
        _study_clips[item] = clip
    clip = _study_clips[item]
    return Response(clip.data, media_type=clip.media_type,
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


# A built UI can share the API's origin. Keep this mount last so API and docs win.
frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if (frontend_dist / "index.html").is_file():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="workbench")
