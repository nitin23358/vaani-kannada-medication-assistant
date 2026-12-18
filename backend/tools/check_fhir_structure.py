"""Check synthetic outputs locally using HL7 R4 JSON Schema and selected ABDM constraints.

Usage from backend: python -m tools.check_fhir_structure path/to/fhir.schema.json.zip path/to/StructureDefinition-MedicationRequest.json
Install the optional jsonschema package for this check. No data leaves the machine.
"""
import argparse
import copy
import json
from pathlib import Path
from zipfile import ZipFile

from jsonschema import Draft6Validator

from app.services.fhir_mapper import build_dosage, build_medication_request, detected_issue
from app.services.nlp_pipeline import extract, simplify
from app.services.safety_checker import check, inject
from app.services.translator import translate


def profile_checks(resource, profile):
    if (profile["url"] != "https://nrces.in/ndhm/fhir/r4/StructureDefinition/MedicationRequest"
            or profile["version"] != "6.5.0"):
        raise ValueError("Expected the NRCeS ABDM 6.5.0 MedicationRequest definition")
    errors = []
    for element in profile["snapshot"]["element"]:
        path = element["path"].split(".")
        if len(path) != 2:
            continue
        name = path[1]
        keys = [name]
        if name.endswith("[x]"):
            keys = [name[:-3] + t["code"][0].upper() + t["code"][1:] for t in element["type"]]
        populated = [resource[key] for key in keys if key in resource]
        count = sum(len(value) if isinstance(value, list) else 1 for value in populated)
        upper = element["max"]
        if count < element["min"] or (upper != "*" and count > int(upper)):
            errors.append(element["path"])
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("schema_zip", type=Path)
    parser.add_argument("profile_json", type=Path)
    parser.add_argument("--examples", type=Path, help="Write synthetic inputs for the HL7 Java validator")
    options = parser.parse_args()
    with ZipFile(options.schema_zip) as archive:
        root = json.loads(archive.read("fhir.schema.json"))
    profile = json.loads(options.profile_json.read_bytes())
    rx = extract("Amoxicillin 500mg 1-0-1 PC for 5 days")
    plain = simplify(rx)
    _, kn, _ = translate(rx, plain)
    passing = check(rx, plain, kn)
    blocked = check(rx, plain, inject(kn, "wrong_frequency"))
    assert passing.passed and not blocked.passed
    order = build_medication_request(rx, build_dosage(rx, kn), "synthetic-order", demo_context=True)
    body = order.model_dump(by_alias=True, exclude_none=True)
    issue = detected_issue("synthetic-order", blocked.mismatches, has_order=True)
    validators = {}
    for item in (body, issue):
        kind = item["resourceType"]
        schema = {"$schema":root["$schema"], "$ref":"#/definitions/" + kind, "definitions":root["definitions"]}
        validators[kind] = Draft6Validator(schema)
        validators[kind].validate(item)
    assert not profile_checks(body, profile)
    missing_requester = {k:v for k,v in body.items() if k != "requester"}
    assert "MedicationRequest.requester" in profile_checks(missing_requester, profile)
    wrong_type = copy.deepcopy(body)
    wrong_type["dosageInstruction"][0]["timing"]["repeat"]["frequency"] = "two"
    assert not validators["MedicationRequest"].is_valid(wrong_type)
    if options.examples:
        options.examples.mkdir(parents=True, exist_ok=True)
        # Declare the target on the test fixture so the CLI checks this specific profile.
        profiled = {**body, "meta": {"profile": [profile["url"]]}}
        for name, resource in (("order", profiled), ("issue", issue)):
            destination = options.examples / (name + ".json")
            if destination.exists() and json.loads(destination.read_bytes()) != resource:
                raise FileExistsError(f"Use a new fixture directory: {destination}")
            destination.write_text(json.dumps(resource, ensure_ascii=False, indent=2), encoding="utf-8")
    print("PASS: MedicationRequest and DetectedIssue satisfy official R4 JSON structure.")
    print("PASS: ABDM 6.5.0 top-level cardinalities and allowed medication choice on the named fixture.")
    print("Negative controls rejected: missing requester (profile), string frequency (R4).")
    print("This check excludes FHIRPath invariants, terminology services, and reference resolution.")


if __name__ == "__main__":
    main()
