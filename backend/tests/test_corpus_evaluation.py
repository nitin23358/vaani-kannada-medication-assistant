from app.services.corpus_evaluation import compare_note
from app.services.n2c2_service import list_samples
from app.services.n2c2_service import discharge_instructions


def test_predictions_depend_only_on_text():
    note = list_samples("test", 0, 1)["items"][0]
    original = compare_note(note)
    without_gold = compare_note({**note, "entities":[]})
    assert original["predicted_entities"] == without_gold["predicted_entities"]
    assert original["extraction_counts"]["tp"] > 0
    assert without_gold["extraction_counts"]["tp"] == 0


def test_wrapped_qualifier_cannot_be_lost_when_importing_an_order():
    note = ("Discharge Medications:\n1. Take one tablet\nexcept on Monday\n"
            "Disp:*60 Tablet(s)* Refills:*0*\n2. Hold aspirin\n\nFollowup:")
    assert discharge_instructions(note) == ["Take one tablet\nexcept on Monday", "Hold aspirin"]
