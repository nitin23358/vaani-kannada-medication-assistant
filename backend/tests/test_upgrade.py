"""Capstone deliverables: shorthand, FHIR coding, DetectedIssue log, audio gate, datasets, n2c2."""
import json
from pathlib import Path

import pytest
from account_client import AccountClient as TestClient

from app import main
from app.services import amr_engine, translator
from app.services import tts_service as tts
from app.services.benchmark import run_benchmark
from app.services.fhir_mapper import build_dosage, build_medication_request
from app.services.n2c2_service import ensure_corpus, list_samples
from app.services.nlp_pipeline import extract, glossary, simplify
from app.services.safety_checker import check, inject

DATA = Path(__file__).resolve().parents[2] / "data"
INJECTIONS = ["wrong_dose", "wrong_frequency", "wrong_meal_timing", "wrong_duration", "wrong_action"]


def rendered(text):
    rx = extract(text)
    english = simplify(rx)
    formal, everyday, method = translator.translate(rx, english)
    return rx, english, formal, everyday, method


@pytest.mark.parametrize("text,fields", [
    ("Paracetamol 650mg 0-0-1 HS", dict(frequency_per_day=1, dayparts=["night"], timing_when=["HS"])),
    ("Metformin 500mg 1-0-0 AC", dict(frequency_per_day=1, dayparts=["morning"], timing_when=["AC"])),
    ("Amoxicillin 500mg 1-0-1 PC x 5d", dict(frequency_per_day=2, dayparts=["morning", "night"], duration_days=5)),
    ("Paracetamol 500mg 1-1-1-1 x 3d", dict(frequency_per_day=4, dayparts=["morning", "afternoon", "evening", "night"])),
    ("Take 2-0-2 after food", dict(dose_quantity=2, frequency_per_day=2, timing_when=["PC"])),
    ("Cefixime 200mg BID PC x 7 days", dict(frequency_per_day=2, duration_days=7)),
    ("Azithromycin 500mg OD AC x 3d", dict(frequency_per_day=1, timing_when=["AC"], duration_days=3)),
    ("Ceftriaxone 1g IV STAT", dict(stat=True, route="intravenous")),
    ("Cetirizine 10mg HS SOS", dict(as_needed=True, timing_when=["HS"])),
    ("Hold the medicine", dict(action="hold", medicine_reference=True)),
    ("Stop taking Aspirin", dict(action="stop", drug_name="Aspirin")),
    ("Augmentin 625mg BID PC x 5d", dict(drug_name="Augmentin", strength="625 mg")),
    ("Take 1 tablet in the morning", dict(dayparts=["morning"], dose_quantity=1)),
])
def test_indian_shorthand_round_trips_in_both_registers(text, fields):
    rx, english, formal, everyday, _ = rendered(text)
    assert not rx.unresolved, rx.unresolved
    for key, value in fields.items():
        assert getattr(rx, key) == value, key
    assert check(rx, english, formal).passed and check(rx, english, everyday).passed
    assert formal != everyday or not (rx.frequency_per_day or rx.timing_when or rx.duration_days)


@pytest.mark.parametrize("text", ["Take 1-0-2", "Take the medicine twice daily", "Ceftriaxone 1g STAT BD"])
def test_ambiguous_shorthand_goes_to_pharmacist(text):
    rx = extract(text)
    assert rx.unresolved
    assert not check(rx, simplify(rx), "").passed


def test_fhir_medication_coding_aware_route_units_and_stat():
    rx = extract("Augmentin 625mg 1 tab BID PC orally x 5d")
    request = build_medication_request(rx, build_dosage(rx, "ಕನ್ನಡ"), "case", demo_context=True)
    body = request.model_dump(by_alias=True, exclude_none=True)
    concept = body["medicationCodeableConcept"]
    assert {"system": "http://www.whocc.no/atc", "code": "J01CR02",
            "display": "Amoxicillin/clavulanic-acid"} in concept["coding"]
    assert concept["extension"][0]["valueCode"] == "Access"
    dosage = body["dosageInstruction"][0]
    assert dosage["route"]["coding"][0] == {"system": "http://snomed.info/sct", "code": "26643006",
                                           "display": "Oral route"}
    assert dosage["doseAndRate"][0]["doseQuantity"]["code"] == "TAB"
    assert dosage["timing"]["repeat"]["when"] == ["PC"]
    assert dosage["patientInstruction"] == rx.raw_text
    stat = extract("Ceftriaxone 1g IV STAT")
    order = build_medication_request(stat, build_dosage(stat), "stat", demo_context=True)
    assert order.priority == "stat" and order.dosageInstruction[0].timing.repeat.count == 1
    assert order.medicationCodeableConcept.extension[0].valueCode == "Watch"


@pytest.mark.parametrize("mode", INJECTIONS)
def test_hard_gate_blocks_audio_for_every_injection_and_logs_issue(mode, monkeypatch):
    def forbidden(*_args, **_kwargs):
        pytest.fail("Speech synthesis was requested for a blocked instruction")
    monkeypatch.setattr(tts, "_synthesize", forbidden)
    source = "Amoxicillin 500mg 1 tab BD PC x 5d"
    with TestClient(main.app) as client:
        item = client.post("/api/process-prescription", json={"raw_text": source, "inject_error": mode}).json()
        safety = item["safety_result"]
        assert not safety["passed"] and item["audio_url"] is None
        assert item["kannada_colloquial"] is None and item["kannada_formal"] is None
        assert item["amr_guidance"] is None and "Ask your pharmacist" in item["audio_status"]
        assert item["original_text"] == source == item["dosage_preview"]["patientInstruction"]
        assert client.get(f"/api/audio/{item['id']}/instruction").status_code == 404
        issue = safety["detected_issue_fhir"]
        assert issue["resourceType"] == "DetectedIssue" and issue["severity"] == "high"
        logged = client.get("/api/detected-issues").json()["items"]
        assert logged[0]["record"] == item["id"] and logged[0]["resource"]["detail"] == issue["detail"]


def test_detected_issue_names_the_exact_mismatch():
    with TestClient(main.app) as client:
        item = client.post("/api/process-prescription", json={
            "raw_text": "Take 1 tablet twice daily after food for 5 days", "inject_error": "wrong_frequency"}).json()
        assert "Frequency mismatch: expected 2/day, got 3/day" in item["safety_result"]["detected_issue_fhir"]["detail"]
        flipped = client.post("/api/process-prescription", json={
            "raw_text": "Hold Aspirin", "inject_error": "wrong_action"}).json()
        assert "Action polarity mismatch: expected hold, got take" in flipped["safety_result"]["mismatches"][0]["message"]


def test_passing_antibiotic_has_speech_and_spoken_amr_research_draft():
    with TestClient(main.app) as client:
        item = client.post("/api/process-prescription", json={"raw_text": "Azithromycin 500mg OD AC x 3d"}).json()
        assert item["safety_result"]["passed"] and item["audio_url"]
        amr = item["amr_guidance"]
        assert amr["category"] == "Watch" and amr["review_status"] == "research_draft"
        assert client.get(item["audio_url"]).status_code == 200
        assert client.get(amr["audio_url"]).status_code == 200
        assert client.get("/api/detected-issues").json()["items"] == []


def test_reviewed_mode_never_speaks_unsigned_amr(monkeypatch):
    monkeypatch.setenv("CM_AUDIO_MODE", "reviewed")
    rx = extract("Amoxicillin 500mg BD")
    guidance = amr_engine.amr_guidance(rx)
    assert guidance["kannada"] is None and not amr_engine.speakable(guidance)


def test_adversarial_benchmark_meets_h2_target_and_shows_hybrid_value():
    report = run_benchmark()
    assert report["total"] == 1500 and report["altered"] == 1000 and report["controls"] == 500
    assert {row["error"]: row["total"] for row in report["by_error"]} == {
        "wrong_dose": 200, "wrong_frequency": 200, "wrong_meal_timing": 200,
        "wrong_duration": 200, "negated_instruction": 200}
    assert report["catch_rate"] >= 0.95 and report["false_alarm_rate"] <= 0.05
    assert report["unsafe_passes"] == len(report["missed_case_ids"])
    negation = next(r for r in report["by_error"] if r["error"] == "negated_instruction")
    # Polarity flips keep every number intact; only the semantic layer can see them.
    assert negation["rules_caught"] == 0 and negation["semantic_caught"] == negation["caught"]
    assert report["rules_only"]["recall"] < report["recall"]


def test_benchmark_endpoint_persists_runs():
    with TestClient(main.app) as client:
        report = client.post("/api/run-benchmark").json()
        assert report["suite"] == "adversarial" and report["target_met"]
        assert client.post("/api/run-benchmark?suite=template").json()["total"] == 1000
        runs = client.get("/api/benchmark-runs").json()["runs"]
        assert [r["suite"] for r in runs[:2]] == ["template", "adversarial"]
        assert client.post("/api/run-benchmark?suite=bogus").status_code == 422


def test_bilingual_corpus_has_500_verified_pairs():
    body = json.loads((DATA / "bilingual_corpus_500.json").read_text(encoding="utf-8"))
    items = body["items"]
    assert len(items) == 500 == len({i["english"].casefold() for i in items})
    for item in items[::25]:
        rx = extract(item["english"])
        english = simplify(rx)
        assert english == item["simplified_english"]
        assert check(rx, english, item["kannada_formal"]).passed
        assert check(rx, english, item["kannada_everyday"]).passed
    with TestClient(main.app) as client:
        page = client.get("/api/bilingual-corpus?q=amoxicillin&limit=5").json()
        assert page["total"] == 500 and 0 < len(page["items"]) <= 5


def test_glossary_size_and_endpoint():
    entries = glossary()
    assert 300 <= len(entries) <= 400
    with TestClient(main.app) as client:
        body = client.get("/api/glossary?q=ಊಟ").json()
        assert body["total"] == len(entries) and body["count"] >= 2
        assert client.get("/api/glossary?category=drug").json()["count"] >= 100


@pytest.mark.parametrize("drug,category", [("Amoxicillin", "Access"), ("Augmentin", "Access"),
    ("Azithromycin", "Watch"), ("Ciprofloxacin", "Watch"), ("Cefixime", "Watch"), ("Doxycycline", "Access"),
    ("Metronidazole", "Access"), ("Meropenem", "Watch"), ("Linezolid", "Reserve")])
def test_aware_database_covers_required_antibiotics(drug, category):
    assert amr_engine.aware_entry(drug)["category"] == category


def test_translator_never_crashes_and_only_uses_verified_neural_output(monkeypatch):
    for key, value in {"CM_ALLOW_NETWORK_TRANSLATION": "1", "BHASHINI_INFERENCE_URL": "https://invalid.test",
                       "BHASHINI_API_KEY": "fixture", "BHASHINI_SERVICE_ID": "fixture"}.items():
        monkeypatch.setenv(key, value)
    rx, english, formal, everyday, _ = rendered("Amoxicillin 500mg 1-0-1 PC for 5 days")

    def outage(_text):
        raise OSError("network down")
    monkeypatch.setattr(translator, "_bhashini_translate", outage)
    *_, method = rendered(rx.raw_text)
    assert method.startswith("offline_glossary_v1") and "Bhashini ULCA unavailable" in method
    monkeypatch.setattr(translator, "_bhashini_translate", lambda _text: "ತಪ್ಪು ಅನುವಾದ")
    _, _, f2, e2, method = rendered(rx.raw_text)
    assert (f2, e2) == (formal, everyday) and "failed verification" in method
    monkeypatch.setattr(translator, "_bhashini_translate", lambda _text: formal)
    *_, method = rendered(rx.raw_text)
    assert method.startswith("Bhashini ULCA") and method.endswith("verified")


def test_n2c2_zip_extraction_and_line_comparisons(tmp_path):
    root = tmp_path / "n2c2_2018_track2_demo_505"
    assert ensure_corpus(root=root) is True
    assert len(list((root / "test").glob("*.ann"))) == 202 and len(list((root / "train").glob("*.txt"))) == 303
    assert ensure_corpus(root=root) is False
    note = list_samples("test", 0, 1)["items"][0]
    rows = note["line_comparisons"]
    assert rows and len(rows) == len(note["medication_lines"])
    labels = [f["label"] for f in rows[0]["fields"]]
    assert labels == ["Drug", "Strength", "Form", "Dosage", "Frequency", "Route", "Duration"]
    assert any(f["status"] == "match" for row in rows for f in row["fields"])


def test_inject_wrong_action_flips_polarity_both_ways():
    for source, expected in (("Take 1 tablet twice daily", "ನಿಲ್ಲಿಸಿ."), ("Hold Aspirin", "ತೆಗೆದುಕೊಳ್ಳಿ.")):
        rx, english, _, everyday, _ = rendered(source)
        altered = inject(everyday, "wrong_action")
        assert altered.endswith(expected) and not check(rx, english, altered).passed
