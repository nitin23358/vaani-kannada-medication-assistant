"""ABDM Prescription record Bundle, pilot-study instruments (H1/H3/H4) and speech providers."""
import random

import pytest
from account_client import AccountClient as TestClient

from app import main
from app.services import study_service as study
from app.services import tts_service as tts


def fake_clip(text):
    return tts.Clip(b"RIFF" + b"\0" * 60, "audio/wav", "test voice")


# ---- ABDM bundle ----

@pytest.mark.parametrize("inject_error,blocked", [(None, False), ("wrong_frequency", True)])
def test_abdm_bundle_wraps_record(monkeypatch, inject_error, blocked):
    monkeypatch.setattr(tts, "_synthesize", fake_clip)
    with TestClient(main.app) as client:
        item = client.post("/api/process-prescription", json={
            "raw_text": "Amoxicillin 500mg 1-0-1 PC x 5d", "inject_error": inject_error}).json()
        bundle = client.get(f"/api/fhir-bundle/{item['id']}").json()
    assert bundle["resourceType"] == "Bundle" and bundle["type"] == "document"
    assert bundle["meta"]["profile"] == ["https://nrces.in/ndhm/fhir/r4/StructureDefinition/DocumentBundle"]
    resources = [e["resource"] for e in bundle["entry"]]
    kinds = [r["resourceType"] for r in resources]
    assert kinds[0] == "Composition"
    assert resources[0]["type"]["coding"][0]["code"] == "440545006"
    assert {"Patient", "Practitioner", "MedicationRequest"} <= set(kinds)
    assert ("DetectedIssue" in kinds) is blocked
    # Every reference inside the bundle resolves to an entry's fullUrl.
    full = {e["fullUrl"] for e in bundle["entry"]}
    order = next(r for r in resources if r["resourceType"] == "MedicationRequest")
    assert order["subject"]["reference"] in full and order["requester"]["reference"] in full
    assert {s["reference"] for s in resources[0]["section"][0]["entry"]} <= full
    # The doctor's instruction text is carried unchanged.
    assert order["dosageInstruction"][0]["text"] == item["fhir_medication_request"]["dosageInstruction"][0]["text"]


def test_abdm_bundle_is_owner_scoped(monkeypatch):
    monkeypatch.setattr(tts, "_synthesize", fake_clip)
    with TestClient(main.app) as client:
        assert client.get("/api/fhir-bundle/doesnotexist").status_code == 404


# ---- Study instruments ----

def test_every_stimulus_passes_safety_and_has_a_key():
    for sid in study.SCENARIOS:
        item = study.scenario(sid)
        assert item["safety"].passed
        assert set(item["key"]) == {"dose", "frequency", "food", "days"}
        assert all(v in study.OPTIONS[k] for k, v in item["key"].items())
    assert any(study.scenario(s)["antibiotic"] for s in study.SCENARIOS)


def test_scoring_comprehension_and_schedule():
    key = study.scenario("s1")["key"]
    good = study.score_comprehension("s1", key, ["morning", "night"])
    assert good["all_correct"] and good["schedule_correct"]
    wrong = study.score_comprehension("s1", {**key, "frequency": "3"}, ["morning", "afternoon"])
    assert not wrong["all_correct"] and wrong["correct"] == 3 and not wrong["schedule_correct"]
    # Bedtime-only: one dose, which must be at night.
    assert study.score_comprehension("s3", study.scenario("s3")["key"], ["night"])["schedule_correct"]
    assert not study.score_comprehension("s3", study.scenario("s3")["key"], ["morning"])["schedule_correct"]


def test_statistics():
    same = study.two_proportion(50, 100, 50, 100)
    assert same["p_value"] == pytest.approx(1.0)
    differ = study.two_proportion(90, 100, 50, 100)
    assert differ["p_value"] < 0.001 and differ["diff"] == pytest.approx(0.4)
    assert study.mcnemar_exact(10, 0) == pytest.approx(2 / 2 ** 10)
    assert study.mcnemar_exact(0, 0) is None
    assert study.mcnemar_exact(5, 5) == 1.0


def test_randomization_uses_both_arms():
    rng = random.Random(7)
    arms = {study.new_session_plan(rng)["arm"] for _ in range(40)}
    assert arms == set(study.ARMS)


def test_study_flow_and_results(monkeypatch):
    monkeypatch.setattr(tts, "_synthesize", fake_clip)
    main._study_clips.clear()
    with TestClient(main.app) as client:
        assert client.post("/api/study/sessions", json={"consent": False}).status_code == 422
        practice = client.post("/api/study/sessions", json={"consent": True, "practice": True}).json()
        session = client.post("/api/study/sessions", json={"consent": True}).json()
        assert session["arm"] in study.ARMS and len(session["scenarios"]) == len(study.SCENARIOS)
        dumped = str(session)
        assert "key" not in session["scenarios"][0] and "required_slots" not in dumped  # no answer leak
        first = session["scenarios"][0]
        if session["arm"] == "english_text":
            assert first["stimulus"]["kind"] == "text"
            assert client.get(f"/api/study/audio/{session['id']}/{first['id']}").status_code == 403
        else:
            assert first["stimulus"]["kind"] == "audio"
            assert client.get(first["stimulus"]["audio_url"]).status_code == 200
        assert client.get(session["amr"]["audio_url"]).status_code == 200
        for item in session["scenarios"]:
            stim = study.scenario(item["id"])
            schedule = stim["required_slots"] or ["morning", "afternoon", "evening"][:stim["frequency"]]
            body = {"scenario": item["id"], "answers": stim["key"], "schedule": schedule}
            assert client.post(f"/api/study/sessions/{session['id']}/responses", json=body).json()["saved"]
            # A second answer for the same item is ignored.
            assert not client.post(f"/api/study/sessions/{session['id']}/responses", json=body).json()["saved"]
        client.post(f"/api/study/sessions/{session['id']}/amr",
                    json={"phase": "pre", "answers": {"q1": True, "q2": False, "q3": True}})
        client.post(f"/api/study/sessions/{session['id']}/amr",
                    json={"phase": "post", "answers": {"q1": False, "q2": False, "q3": True}})
        client.post(f"/api/study/sessions/{practice['id']}/responses",
                    json={"scenario": "s1", "answers": {}, "schedule": []})
        bad = client.post(f"/api/study/sessions/{session['id']}/responses",
                          json={"scenario": "s99", "answers": {}, "schedule": []})
        assert bad.status_code == 422
        results = client.get("/api/study/results").json()
    arm = results["arms"][session["arm"]]
    assert arm["participants"] == 1 and arm["comprehension_rate"] == 1.0 and arm["schedule_rate"] == 1.0
    assert results["excluded_practice"] == 1
    other = [a for a in study.ARMS if a != session["arm"]][0]
    assert results["arms"][other]["participants"] == 0  # practice run excluded
    assert results["h4"]["improved"] == 1 and results["h4"]["worsened"] == 0
    assert not results["enough_data"]


# ---- Speech providers ----

def test_bhashini_tts_is_gated_and_validated(monkeypatch):
    calls = []
    monkeypatch.setattr(tts, "_espeak", lambda text: tts.Clip(b"x", "audio/wav", "espeak"))
    monkeypatch.setattr(tts, "_edge", lambda text: (_ for _ in ()).throw(RuntimeError()))
    monkeypatch.setattr(tts, "_gtts", lambda text: (_ for _ in ()).throw(RuntimeError()))
    monkeypatch.setattr(tts, "_bhashini", lambda text: calls.append(text) or tts.Clip(b"RIFF", "audio/wav", "bh"))
    assert tts._synthesize("ಪರೀಕ್ಷೆ").provider == "espeak" and not calls  # network off
    monkeypatch.setenv("CM_ALLOW_NETWORK_TTS", "1")
    assert tts._synthesize("ಪರೀಕ್ಷೆ").provider == "espeak" and not calls  # not configured
    for key in ("BHASHINI_INFERENCE_URL", "BHASHINI_API_KEY", "BHASHINI_TTS_SERVICE_ID"):
        monkeypatch.setenv(key, "x")
    assert tts._synthesize("ಪರೀಕ್ಷೆ").provider == "bh" and calls == ["ಪರೀಕ್ಷೆ"]
    assert tts._synthesize("ಪರೀಕ್ಷೆ", local_only=True).provider == "espeak"


def test_parler_speaker_choice(monkeypatch):
    assert tts._parler_speaker() == "Anu"
    monkeypatch.setenv("PARLER_SPEAKER", "Suresh")
    assert tts._parler_speaker() == "Suresh"
    monkeypatch.setenv("PARLER_SPEAKER", "Unknown")
    assert tts._parler_speaker() == "Anu"
