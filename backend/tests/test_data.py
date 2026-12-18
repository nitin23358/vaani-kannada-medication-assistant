import pytest

from app.schemas import ExtractedPrescription, FHIRMedicationRequest
from app.services.fhir_mapper import build_dosage, build_medication_request, detected_issue
from app.services.n2c2_service import list_samples, parse_annotations


@pytest.mark.parametrize("split,count,note", [("test",202,"100533"),("train",303,"100072")])
def test_archive_offsets_and_relations(split, count, note):
    sample = list_samples(split, limit=1)
    doc = sample["items"][0]
    assert sample["total"] == count and doc["id"] == note
    entities = {e["id"]:e for e in doc["entities"]}
    for e in entities.values():
        assert doc["text"][e["start"]:e["end"]] == e["text"]
    for edge in doc["relations"]:
        assert entities[edge["arg2"]]["label"] == "Drug"
        assert edge["label"] == entities[edge["arg1"]]["label"] + "-Drug"
    assert doc["medication_lines"] and "Sig:" in doc["medication_lines"][0]
    if split == "train":
        assert {r["arg2"] for r in doc["relations"] if r["arg1"]=="T19"} == {"T17","T18"}


def test_annotation_errors_and_discontinuous():
    entities, _ = parse_annotations("red or blue", "T1\tDrug 0 3;7 11\tred blue")
    assert entities[0]["spans"] == [[0,3],[7,11]]
    with pytest.raises(ValueError, match="endpoints"):
        parse_annotations("A","T1\tDrug 0 1\tA\nR1\tDosage-Drug Arg1:T2 Arg2:T1")
    with pytest.raises(ValueError, match="surface"):
        parse_annotations("A","T1\tDrug 0 1\tB")
    with pytest.raises(ValueError):
        list_samples("../")


def test_fhir_demo_and_anonymous_projection():
    original = "Amoxicillin 500 mg: take 1 tablet twice daily after food for 5 days"
    rx = ExtractedPrescription(raw_text=original, drug_name="Amoxicillin", strength="500 mg",
        dose_quantity=1, dose_unit="tablet", frequency_per_day=2, timing_when=["PC"], duration_days=5)
    dosage = build_dosage(rx, "ಮಾತ್ರೆ")
    assert build_medication_request(rx,dosage,"case") is None
    request = build_medication_request(rx,dosage,"case",demo_context=True)
    resource = request.model_dump(by_alias=True,exclude_none=True)
    assert FHIRMedicationRequest.model_validate(resource) == request
    serialized = resource["dosageInstruction"][0]
    assert serialized["patientInstruction"] == original
    assert serialized["timing"]["repeat"] == {"frequency":2,"period":1,"periodUnit":"d","when":["PC"],
        "boundsDuration":{"value":5,"unit":"days","system":"http://unitsofmeasure.org","code":"d"}}
    assert serialized["doseAndRate"][0]["doseQuantity"]["value"] == 1
    assert serialized["_patientInstruction"]["extension"][0]["extension"][1]["valueString"]=="ಮಾತ್ರೆ"
    assert "route" not in serialized
    assert build_medication_request(ExtractedPrescription(raw_text="take 1"),dosage,"case",demo_context=True) is None
    issue = detected_issue("case",[{"field":"Frequency","expected":"2/day","actual":"3/day"}],True)
    assert "2/day" in issue["detail"] and "3/day" in issue["detail"]
    assert issue["implicated"] == [{"reference":"MedicationRequest/case"}]
    assert "implicated" not in detected_issue("anon", [{"message":"Ambiguous timing"}])
