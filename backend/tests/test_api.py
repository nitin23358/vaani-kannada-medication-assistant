import io
import json
import wave
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from account_client import AccountClient as TestClient

from app import main
from app.services import tts_service as tts
from app.services.nlp_pipeline import extract, simplify
from app.services.safety_checker import check
from app.services.translator import translate

TEXT = "Take 1 tablet twice daily after food for 5 days"
NAMED = "Amoxicillin 500mg 1-0-1 PC for 5 days"


def process(client, source=TEXT, **kwargs):
    response = client.post("/api/process-prescription", json={"raw_text":source, **kwargs})
    assert response.status_code == 200, response.text
    return response.json()


def test_real_speech_and_session_scope():
    with TestClient(main.app) as browser:
        result = process(browser, NAMED)
        assert result["safety_result"]["passed"]
        assert result["amr_guidance"]["category"] == "Access"
        assert result["amr_guidance"]["review_status"] == "research_draft"
        dosage = result["fhir_medication_request"]["dosageInstruction"][0]
        assert dosage["patientInstruction"] == NAMED
        assert dosage["_patientInstruction"]["extension"][0]["extension"][1]["valueString"] == result["kannada_colloquial"]
        reply = browser.get(result["audio_url"])
        assert reply.status_code == 200
        with wave.open(io.BytesIO(reply.content), "rb") as speech:
            assert speech.getnframes() > speech.getframerate()
        cookie = browser.cookies.get("vaani_account")
        browser.cookies.clear()
        assert browser.get(result["audio_url"]).status_code == 401
        assert browser.get("/api/history").status_code == 401
        browser.cookies.set("vaani_account", cookie)
        assert browser.get(result["audio_url"]).content == reply.content
        assert process(browser, inject_error="wrong_frequency")["audio_url"] is None
        assert browser.get(result["audio_url"]).status_code == 404
        history = browser.get("/api/history").json()["items"]
        assert len(history) == 2
        assert all(x["audio_url"] is None for x in history)


def test_blocked_never_renders_and_digest_binds_text(monkeypatch):
    def forbidden(*_):
        pytest.fail("Provider called without a valid grant")
    monkeypatch.setattr(tts, "_synthesize", forbidden)
    rx = extract(TEXT)
    en = simplify(rx)
    _, kn, _ = translate(rx, en)
    allowed = check(rx,en,kn)
    with pytest.raises(tts.SafetyBlockedError):
        tts.generate_audio(kn + ".", allowed)
    blocked = allowed.model_copy(update={"passed":False})
    with pytest.raises(tts.SafetyBlockedError):
        tts.generate_audio(kn, blocked)
    with TestClient(main.app) as browser:
        result = process(browser, inject_error="wrong_frequency")
        assert result["kannada_formal"] is None and result["audio_url"] is None
        assert "expected 2/day, got 3/day" in result["safety_result"]["detected_issue_fhir"]["detail"]
        assert browser.get(f"/api/audio/{result['id']}/instruction").status_code == 404


def test_provider_outages_fall_back_with_identical_checked_text(monkeypatch):
    inputs = []

    def unavailable(text):
        inputs.append(text)
        raise tts.SpeechUnavailable("Simulated offline provider")

    for name in ("_parler", "_edge", "_gtts"):
        monkeypatch.setattr(tts, name, unavailable)
    monkeypatch.setenv("INDIC_PARLER_MODEL_DIR", "unavailable-test-directory")
    monkeypatch.setenv("CM_ALLOW_NETWORK_TTS", "1")
    with TestClient(main.app) as browser:
        item = process(browser)
        assert inputs == [item["kannada_colloquial"]] * 3
        assert "eSpeak" in item["audio_status"]
        with wave.open(io.BytesIO(browser.get(item["audio_url"]).content)) as clip:
            assert clip.getnframes() > 0


def test_english_change_blocks_before_translate(monkeypatch):
    monkeypatch.setattr(main, "simplify", lambda rx: rx.raw_text.replace("twice","three times"))
    monkeypatch.setattr(main, "translate", lambda *_: pytest.fail("Translation must be skipped"))
    with TestClient(main.app) as c:
        item = process(c)
        assert item["safety_result"]["passed"] is False
        assert item["translation_method"] == "blocked_before_translation"
        assert item["safety_result"]["mismatches"][0]["stage"] == "simplification"


def test_slow_render_cannot_replace_newer_block(monkeypatch):
    started, finish = Event(), Event()

    def slow(*_):
        started.set()
        assert finish.wait(10)
        return tts.Clip(b"test-only result", "audio/wav", "test-provider")

    monkeypatch.setattr(tts, "generate_audio", slow)
    with TestClient(main.app) as c, ThreadPoolExecutor(1) as pool:
        c.get("/api/session")
        older = pool.submit(process,c)
        assert started.wait(10)
        newest = process(c, inject_error="wrong_dose")
        finish.set()
        abandoned = older.result(10)
        assert not abandoned["audio_url"]
        assert c.get(f"/api/audio/{abandoned['id']}/instruction").status_code == 404
        assert c.post("/api/invalidate",json={"id":abandoned["id"]}).json() == {"invalidated":False}
        assert c.post("/api/invalidate",json={"id":newest["id"]}).json() == {"invalidated":True}


def test_exact_clip_approval_and_withdrawal_without_rerender(tmp_path, monkeypatch):
    monkeypatch.setenv("CM_AUDIO_MODE","reviewed")
    manifest = tmp_path / "reviews.json"
    monkeypatch.setenv("CM_AUDIO_REVIEWS",str(manifest))
    data = b"test fixture bytes, never production speech"
    monkeypatch.setattr(tts, "generate_audio", lambda *_: tts.Clip(data, "audio/wav", "fixture"))
    with TestClient(main.app) as c:
        item = process(c)
        url = f"/api/audio/{item['id']}/instruction"
        assert item["audio_url"] is None
        assert c.get(url).status_code == 423
        manifest.write_text(json.dumps([{"text_sha256":tts.digest(item["kannada_colloquial"]),
            "audio_sha256":tts.digest(data),"purpose":"instruction","provider":"fixture","state":"approved",
            "clinical_reviewer":"synthetic clinician","kannada_listeners":["synthetic A","synthetic B"],
            "expires":"2099-01-01"}]), encoding="utf-8")
        assert c.get("/api/history").json()["items"][0]["audio_url"] == url
        assert c.get(url).content == data
        manifest.write_text("[]",encoding="utf-8")
        assert c.get("/api/history").json()["items"][0]["audio_url"] is None
        assert c.get(url).status_code == 423


def test_education_has_separate_asset_and_live_withdrawal(tmp_path, monkeypatch):
    from app.services import amr_engine

    release = {"id":"qa","version":"1","english":"Synthetic fixture","kannada":"ಪರೀಕ್ಷೆ",
               "source":"test fixture","scope":["Access"],"expires":"2099-01-01","state":"approved"}
    checksum = amr_engine.message_digest(release)
    for role in ("clinical_review","kannada_review"):
        release[role] = {"reviewer":"test-only " + role, "sha256":checksum, "date":"2020-01-01"}
    manifest = tmp_path / "messages.json"
    monkeypatch.setattr(amr_engine,"MESSAGES",manifest)
    manifest.write_text(json.dumps({"messages":[release]}),encoding="utf-8")
    monkeypatch.setattr(tts,"_synthesize",lambda text: tts.Clip(text.encode(),"audio/wav","test fixture"))
    with TestClient(main.app) as c:
        item = process(c, NAMED)
        advice = item["amr_guidance"]
        assert advice["review_status"] == "approved"
        assert c.get(advice["audio_url"]).content == advice["kannada"].encode()
        assert c.get(item["audio_url"]).content != c.get(advice["audio_url"]).content
        release["state"] = "withdrawn"
        manifest.write_text(json.dumps({"messages":[release]}),encoding="utf-8")
        assert c.get(advice["audio_url"]).status_code == 423
        assert c.get(item["audio_url"]).status_code == 200
        assert c.get("/api/history").json()["items"][0]["amr_guidance"]["kannada"] is None
