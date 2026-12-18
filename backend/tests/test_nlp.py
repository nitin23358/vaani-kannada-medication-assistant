import pytest

from app.schemas import ExtractedPrescription
from app.services.nlp_pipeline import extract, glossary, simplify
from app.services.translator import translate


@pytest.mark.parametrize("text,drug,frequency,timing,duration,amount,unit", [
    ("Amox 500mg 1-0-1 PC x 5d", "Amoxicillin", 2, ["PC"], 5, 1, None),
    ("Paracetamol 650mg TDS SOS", "Paracetamol", 3, [], None, None, None),
    ("Azithromycin 500mg OD AC x 3d", "Azithromycin", 1, ["AC"], 3, None, None),
    ("Take 1 tablet twice daily after food for 5 days", None, 2, ["PC"], 5, 1, "tablet"),
    ("Azithromycin 250 mg tablet 1-1-1 for 1 day", "Azithromycin", 3, [], 1, 1, None),
    ("Take 2 capsules QID HS", None, 4, ["HS"], None, 2, "capsule"),
    ("Take 500 mg of Paracetamol twice daily", "Paracetamol", 2, [], None, 500, "mg"),
    ("Take 0.5 tablet by mouth once daily", None, 1, [], None, 0.5, "tablet"),
    ("Hold Aspirin", "Aspirin", None, [], None, None, None),
])
def test_extraction_and_plain_english_roundtrip(text, drug, frequency, timing, duration, amount, unit, monkeypatch):
    monkeypatch.delenv("INDICTRANS2_MODEL_DIR", raising=False)
    rx = extract(text)
    assert rx.unresolved == []
    assert (rx.drug_name, rx.frequency_per_day, rx.timing_when, rx.duration_days,
            rx.dose_quantity, rx.dose_unit) == (drug, frequency, timing, duration, amount, unit)
    plain = simplify(rx)
    assert extract(plain).model_dump(exclude={"raw_text"}) == rx.model_dump(exclude={"raw_text"})
    formal, everyday, method = translate(rx, plain)
    assert formal and everyday and method == "offline_glossary_v1"
    if frequency:
        assert "ದಿನಕ್ಕೆ" in everyday
    assert text == rx.raw_text


@pytest.mark.parametrize("text", [
    "Take 0 tablets daily", "Take -1 tablet daily", "Take .5 tablets daily",
    "Take 1/2 tablet daily", "Take 1 tablet every other day", "Take 1 tablet if needed for pain",
    "Amoxicillin 500mg OD right eye", "Amoxicillin BD and Ciprofloxacin TDS",
    "Take Amoxicillin 500 mg twice daily", "Do not take aspirin BD",
    "Hold aspirin if blood pressure is low", "Take 1 tablet AC PC",
    "UnknownBrand 20mg BD", "Take 1 tablet BID TID", "Take 1 tablet for 0 days",
])
def test_unknown_or_conflicting_details_block(text):
    rx = extract(text)
    assert rx.unresolved
    assert translate(rx, simplify(rx)) == ("", "", "blocked_source")
    ExtractedPrescription.model_validate(rx.model_dump())


def test_glossary_is_unique_and_has_real_kannada_entries():
    entries = glossary()
    assert len(entries) >= 350
    assert all(any("\u0c80" <= c <= "\u0cff" for c in entry["kannada"]) for entry in entries.values())


def test_slots_keep_unit_absent_and_sos_survives():
    rx = extract("Amox 500mg 1-0-1 PC x 5d")
    assert rx.dayparts == ["morning", "night"] and rx.dose_unit is None
    prn = extract("Paracetamol 650mg TDS SOS")
    assert prn.as_needed and "ಅಗತ್ಯವಿದ್ದಾಗ" in translate(prn, simplify(prn))[1]
