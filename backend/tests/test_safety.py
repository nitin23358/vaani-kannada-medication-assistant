import json
from datetime import date, timedelta

import pytest

from app.services import amr_engine
from app.services.benchmark import run_benchmark
from app.services.nlp_pipeline import extract, simplify
from app.services.safety_checker import check, inject
from app.services.translator import translate

SENTENCE = "Take 1 tablet twice daily after food for 5 days"


def fixture(text=SENTENCE):
    rx = extract(text)
    en = simplify(rx)
    formal, everyday, _ = translate(rx, en)
    return rx, en, formal, everyday


@pytest.mark.parametrize("text", [SENTENCE, "Amoxicillin 500mg 1-0-1 PC for 5 days",
                                  "Paracetamol 650mg TDS SOS", "Azithromycin 500mg OD AC x 3d"])
def test_both_registers_and_exact_hash(text):
    import hashlib
    rx, en, formal, kn = fixture(text)
    for candidate in (formal, kn):
        result = check(rx, en, candidate)
        assert result.passed, result.mismatches
        assert result.checked_text_sha256 == hashlib.sha256(candidate.encode()).hexdigest()


@pytest.mark.parametrize("mode,field", [("wrong_dose","dose_quantity"),("wrong_frequency","frequency_per_day"),
                                        ("wrong_duration","duration_days"),("wrong_meal_timing","timing_when")])
def test_changed_candidate(mode, field):
    rx, en, _, kn = fixture()
    result = check(rx,en,inject(kn,mode))
    assert not result.passed and not result.checked_text_sha256
    assert field in {m["field"] for m in result.mismatches}
    assert result.detected_issue_fhir["resourceType"] == "DetectedIssue"


def test_named_dose_edit_preserves_strength():
    rx, en, _, kn = fixture("Amoxicillin 500mg 1-0-1 PC for 5 days")
    result = check(rx,en,inject(kn,"wrong_dose"))
    assert {m["field"] for m in result.mismatches} == {"dose_quantity"}


def test_unknown_negation_and_english_drift():
    rx,en,_,kn = fixture()
    assert not check(rx,en,kn+" ತೆಗೆದುಕೊಳ್ಳಬೇಡಿ").passed
    result = check(rx,en,kn.replace("ತೆಗೆದುಕೊಳ್ಳಿ","ನಿಲ್ಲಿಸಿ"))
    assert result.rule_score == 1 and result.semantic_score < 1 and not result.passed
    assert not check(rx,en.replace("twice","once"),kn).passed
    assert check(rx,en,kn.replace("1","೧").replace("5","ಐದು")).passed


@pytest.mark.parametrize("drug,category", [("Amoxicillin","Access"),("Azithromycin","Watch"),
    ("Ciprofloxacin","Watch"),("Cefixime","Watch"),("Doxycycline","Access"),
    ("Metronidazole","Access"),("Linezolid","Reserve"),("Meropenem","Watch")])
def test_aware_matches_withhold_unsigned_content(drug, category, monkeypatch):
    rx = extract(drug+" 500mg BD")
    # Reviewed (patient) mode: an unsigned draft is never shown or spoken.
    monkeypatch.setenv("CM_AUDIO_MODE", "reviewed")
    result = amr_engine.amr_guidance(rx)
    assert result["category"] == category
    assert not result["english"] and not result["kannada"]
    assert result["review_status"] != "approved" and not amr_engine.speakable(result)
    # Research mode: the category-specific draft is shown, clearly labeled, never "approved".
    monkeypatch.delenv("CM_AUDIO_MODE")
    draft = amr_engine.amr_guidance(rx)
    if draft["review_status"] == "route_unresolved":
        # Route-specific WHO rows: no advice until the route is known.
        assert draft["english"] is None and not amr_engine.speakable(draft)
        return
    assert draft["review_status"] == "research_draft" and draft["english"] and draft["kannada"]
    assert category in draft["english"] and "Not yet signed off" in draft["review_note"]


def test_amr_exact_release_lifecycle(monkeypatch, tmp_path):
    rx = extract("Amoxicillin 500mg BD")
    assert amr_engine.amr_guidance(extract("Paracetamol 650mg BD")) is None
    msg = json.loads(amr_engine.MESSAGES.read_text("utf8"))["messages"][0]
    msg.update(state="approved", expires=(date.today()+timedelta(days=1)).isoformat())
    for key in ("clinical_review","kannada_review"):
        msg[key] = {"reviewer":"simulated test-only reviewer", "date":date.today().isoformat(),
                    "sha256":amr_engine.message_digest(msg)}
    path = tmp_path/"fixture.json"
    monkeypatch.setattr(amr_engine,"MESSAGES",path)
    def publish():
        path.write_text(json.dumps({"messages":[msg]}), encoding="utf8")
        return amr_engine.amr_guidance(rx)
    assert publish()["review_status"] == "approved"
    msg["kannada"] += "!"
    assert publish()["kannada"] is None


def test_benchmark_counts_and_targeted_detection():
    stats = run_benchmark("template")
    assert stats["altered"] == stats["controls"] == 500
    assert len(stats["by_error"]) == 4
    assert sum(stats["confusion"].values()) == 1000
    assert sum(x["caught"] for x in stats["by_error"]) == stats["confusion"]["tp"]


def test_opaque_text_and_outage_are_uncredited_reviews(monkeypatch):
    rx,en,_,kn = fixture()
    opaque = check(rx,en,"ಅಸ್ಪಷ್ಟ ಪಠ್ಯ")
    assert opaque.risk_level == "review" and not opaque.passed
    assert {m["field"] for m in opaque.mismatches} == {"coverage"}
    monkeypatch.setenv("KANNADA_NLI_MODEL_DIR","missing-test-directory")
    def unavailable(*args):
        raise OSError("fixture model unavailable")
    monkeypatch.setattr("app.services.safety_checker.nli_agrees",unavailable)
    result = check(rx,en,kn)
    assert not result.passed and result.risk_level == "review"
    assert {m["field"] for m in result.mismatches} == {"meaning"}


@pytest.mark.parametrize("source",["Take 1 tablet QID HS","Take 0.10000000000000001 tablet daily"])
def test_conflicting_bedtime_or_lost_precision_blocks_source(source):
    rx,en,_,kn = fixture(source)
    result = check(rx,en,kn)
    assert result.risk_level == "review" and not result.passed
    assert result.mismatches[0]["field"] == "source"


def test_explicit_named_mass_dose_and_product_strength_are_distinct():
    rx,en,_,kn = fixture("Take 500 mg of Amoxicillin once daily")
    assert rx.strength is None and rx.dose_quantity == 500
    assert check(rx,en,kn).passed
    result = check(rx,en,kn.replace("500 ", "ಔಷಧದ ಸಾಮರ್ಥ್ಯ 500 "))
    assert not result.passed and "strength" in {m["field"] for m in result.mismatches}


def test_sub_float_precision_candidate_dose_cannot_pass():
    rx,en,_,kn = fixture()
    assert not check(rx,en,kn.replace("1 ಮಾತ್ರೆ","1.00000000000000001 ಮಾತ್ರೆ")).passed
