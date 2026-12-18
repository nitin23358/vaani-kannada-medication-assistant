"""Read-only FHIR R4 projections. Synthetic context must be explicitly requested."""
import re
from datetime import datetime, timezone

from app.schemas import Dosage, ExtractedPrescription, FHIRMedicationRequest

UCUM = "http://unitsofmeasure.org"
TRANSLATION = "http://hl7.org/fhir/StructureDefinition/translation"
DAYPARTS = {"morning":"MORN", "afternoon":"AFT", "evening":"EVE", "night":"NIGHT"}
SNOMED = "http://snomed.info/sct"
ATC = "http://www.whocc.no/atc"
LOCAL_MEDICATION = "urn:group23:kannada-assistant:medication"
AWARE_EXTENSION = "urn:group23:kannada-assistant:StructureDefinition/who-aware-category"
DOSE_FORM = "http://terminology.hl7.org/CodeSystem/v3-orderableDrugForm"
# SNOMED CT route codes from the FHIR R4 example route value set.
ROUTE_CODES = {"oral": ("26643006", "Oral route"), "intravenous": ("47625008", "Intravenous route"),
               "subcutaneous": ("34206005", "Subcutaneous route"), "topical": ("6064005", "Topical route"),
               "inhalation": ("18679011", "Inhalation route")}
FORM_UNITS = {"tablet": ("TAB", "Tablet"), "capsule": ("CAP", "Capsule"), "drop": ("DROP", "Drops"),
              "puff": ("INHL", "Inhalant")}


def build_dosage(rx: ExtractedPrescription, kannada: str | None = None) -> Dosage:
    data = {"text": rx.raw_text, "patientInstruction": rx.raw_text}
    repeat = {}
    if rx.frequency_per_day is not None:
        repeat.update(frequency=rx.frequency_per_day, period=1, periodUnit="d")
    # A combination such as PC + morning/night retains meal timing in the code
    # and dayparts in the original text. Repeated 'when' codes are alternatives.
    events = [code for code in rx.timing_when if code in {"AC", "PC", "HS", "C"}]
    if len(events) == 1:
        repeat["when"] = events
    elif not events and rx.dayparts and all(p.lower() in DAYPARTS for p in rx.dayparts):
        repeat["when"] = [DAYPARTS[p.lower()] for p in rx.dayparts]
    if rx.stat:
        repeat["count"] = 1
    if rx.duration_days is not None:
        repeat["boundsDuration"] = dict(value=rx.duration_days, unit="days", system=UCUM, code="d")
    if repeat:
        data["timing"] = {"repeat": repeat}
    if rx.dose_quantity is not None and rx.dose_unit:
        quantity = {"value": rx.dose_quantity, "unit": rx.dose_unit}
        if rx.dose_unit in {"mg", "g", "mL", "L", "mcg"}:
            quantity.update(system=UCUM, code="ug" if rx.dose_unit == "mcg" else rx.dose_unit)
        elif rx.dose_unit in FORM_UNITS:
            quantity.update(system=DOSE_FORM, code=FORM_UNITS[rx.dose_unit][0])
        data["doseAndRate"] = [{"doseQuantity": quantity}]
    if rx.route:
        data["route"] = {"text": rx.route}
        if rx.route in ROUTE_CODES:
            code, display = ROUTE_CODES[rx.route]
            data["route"]["coding"] = [{"system": SNOMED, "code": code, "display": display}]
    if rx.as_needed:
        data["asNeededBoolean"] = True
    if kannada:
        data["_patientInstruction"] = {"extension": [{"url": TRANSLATION, "extension": [
            {"url": "lang", "valueCode": "kn"}, {"url": "content", "valueString": kannada}
        ]}]}
    return Dosage.model_validate(data)


def build_medication_request(rx: ExtractedPrescription, dosage: Dosage, record_id: str,
                             *, demo_context: bool = False) -> FHIRMedicationRequest | None:
    if not demo_context or not rx.drug_name or rx.unresolved:
        return None
    if not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", record_id):
        raise ValueError("Invalid FHIR resource id")
    return FHIRMedicationRequest(id=record_id, status="draft", intent="proposal",
        priority="stat" if rx.stat else None,
        medicationCodeableConcept=medication_concept(rx), subject={"reference":"Patient/synthetic-demo"},
        requester={"reference":"Practitioner/synthetic-demo"}, authoredOn="2026-01-01",
        dosageInstruction=[dosage])


def medication_concept(rx: ExtractedPrescription) -> dict:
    """Project-local code plus the WHO ATC code and AWaRe group when the drug is an antibiotic.

    SNOMED CT product codes need a licensed terminology server (NRCeS/SNOMED
    International) and are deliberately not guessed here.
    """
    from app.services.amr_engine import aware_entry

    product = " ".join(part for part in (rx.drug_name, rx.strength, rx.form) if part)
    slug = re.sub(r"[^a-z0-9]+", "-", rx.drug_name.casefold()).strip("-")
    concept = {"text": product, "coding": [{"system": LOCAL_MEDICATION, "code": slug, "display": rx.drug_name}]}
    entry = aware_entry(rx.drug_name, rx.route)
    if entry:
        concept["coding"].append({"system": ATC, "code": entry["atc"], "display": entry["name"]})
        concept["extension"] = [{"url": AWARE_EXTENSION, "valueCode": entry["category"]}]
    return concept


def detected_issue(record_id: str, mismatches: list[dict], has_order: bool = False) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", record_id):
        raise ValueError("Invalid FHIR resource id")
    details = []
    for mismatch in mismatches:
        reason = mismatch.get("message") or mismatch.get("detail")
        if not reason:
            observed = mismatch.get("actual", mismatch.get("observed"))
            reason = f"{mismatch.get('field', 'Instruction')}: expected {mismatch.get('expected')}, got {observed}"
        details.append(str(reason))
    fields = {m.get("field") for m in mismatches}
    code, display = (("DOSEIVL", "Dose interval alert") if fields == {"frequency_per_day"} else
                     ("DOSEDUR", "Dose duration alert") if fields == {"duration_days"} else
                     ("DOSE", "Dosage problem"))
    clinical = any(m.get("field") not in {"coverage", "source", "meaning"} for m in mismatches)
    issue = {"resourceType":"DetectedIssue", "id":record_id, "status":"final",
             "code":{"coding":[{"system":"http://terminology.hl7.org/CodeSystem/v3-ActCode",
                                "code":code, "display":display}],
                     "text":"Medication instruction translation safety issue"},
             "severity":"high" if clinical else "moderate",
             "identifiedDateTime":datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
             "detail":" | ".join(details) or "Critical instruction meaning could not be verified.",
             "mitigation":[{"action":{"text":"Blocked speech and displayed Ask your pharmacist."}}]}
    if has_order:
        issue["implicated"] = [{"reference":f"MedicationRequest/{record_id}"}]
    return issue


NRCES = "https://nrces.in/ndhm/fhir/r4/StructureDefinition/"
PRESCRIPTION_RECORD = {"system": SNOMED, "code": "440545006", "display": "Prescription record"}


def abdm_bundle(result: dict) -> dict:
    """ABDM "Prescription record" document Bundle (NRCeS FHIR IG structure).

    Composition → Patient, Practitioner, MedicationRequest, and the DetectedIssue when the
    safety gate blocked. Patient and Practitioner are synthetic placeholders: the app stores
    no identity. The MedicationRequest is copied unchanged, so the order is never edited.
    Structure follows the NRCeS profiles; it has not been run through the official validator.
    """
    record = result["id"]
    if not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", record):
        raise ValueError("Invalid FHIR resource id")
    stamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    urn = lambda kind: f"urn:uuid:{_uuid(record, kind)}"
    refs = {"Patient/synthetic-demo": urn("patient"), "Practitioner/synthetic-demo": urn("practitioner"),
            f"MedicationRequest/{record}": urn("medication-request")}
    order = result.get("fhir_medication_request")
    issue = (result.get("safety_result") or {}).get("detected_issue_fhir")
    patient = {"resourceType": "Patient", "id": _uuid(record, "patient"),
               "meta": {"profile": [NRCES + "Patient"]},
               "identifier": [{"system": "urn:group23:synthetic-patient", "value": "synthetic-demo"}],
               "name": [{"text": "Synthetic demo patient"}]}
    practitioner = {"resourceType": "Practitioner", "id": _uuid(record, "practitioner"),
                    "meta": {"profile": [NRCES + "Practitioner"]},
                    "identifier": [{"system": "urn:group23:synthetic-practitioner", "value": "synthetic-demo"}],
                    "name": [{"text": "Synthetic demo prescriber"}]}
    section_entries, entries = [], []
    if order:
        order = _rewrite_refs(dict(order), refs)
        order["id"] = _uuid(record, "medication-request")
        order.setdefault("meta", {})["profile"] = [NRCES + "MedicationRequest"]
        entries.append({"fullUrl": urn("medication-request"), "resource": order})
        section_entries.append({"reference": urn("medication-request")})
    if issue:
        issue = _rewrite_refs(dict(issue), refs)
        issue["id"] = _uuid(record, "detected-issue")
        entries.append({"fullUrl": urn("detected-issue"), "resource": issue})
        section_entries.append({"reference": urn("detected-issue")})
    composition = {
        "resourceType": "Composition", "id": _uuid(record, "composition"),
        "meta": {"profile": [NRCES + "PrescriptionRecord"]},
        "language": "en", "status": "final" if order and not issue else "preliminary",
        "type": {"coding": [PRESCRIPTION_RECORD], "text": "Prescription record"},
        "subject": {"reference": urn("patient"), "display": "Synthetic demo patient"},
        "date": stamp, "author": [{"reference": urn("practitioner"), "display": "Synthetic demo prescriber"}],
        "title": "Prescription record",
        "section": [{"title": "Prescription record", "code": {"coding": [PRESCRIPTION_RECORD]},
                     "entry": section_entries}],
    }
    if not section_entries:
        composition["section"][0]["emptyReason"] = {"text": "Medication could not be identified"}
    return {
        "resourceType": "Bundle", "id": _uuid(record, "bundle"),
        "meta": {"profile": [NRCES + "DocumentBundle"], "lastUpdated": stamp},
        "identifier": {"system": "urn:group23:kannada-assistant:bundle", "value": record},
        "type": "document", "timestamp": stamp,
        "entry": [{"fullUrl": urn("composition"), "resource": composition},
                  {"fullUrl": urn("patient"), "resource": patient},
                  {"fullUrl": urn("practitioner"), "resource": practitioner}, *entries],
    }


def _uuid(record: str, kind: str) -> str:
    import uuid
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"urn:group23:{record}:{kind}"))


def _rewrite_refs(value, refs):
    if isinstance(value, dict):
        return {k: (refs.get(v, v) if k == "reference" and isinstance(v, str) else _rewrite_refs(v, refs))
                for k, v in value.items()}
    if isinstance(value, list):
        return [_rewrite_refs(v, refs) for v in value]
    return value
