"""Shared API contracts. Missing source facts stay absent throughout the pipeline."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True, strict=True)


class ExtractedPrescription(Contract):
    raw_text: str
    drug_name: str | None = None
    strength: str | None = None
    form: str | None = None
    dose_quantity: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    dose_unit: str | None = None
    frequency_per_day: int | None = Field(default=None, gt=0)
    timing_when: list[str] = Field(default_factory=list)
    dayparts: list[str] = Field(default_factory=list)
    duration_days: int | None = Field(default=None, gt=0)
    route: str | None = None
    action: Literal["take","hold","stop","continue"] = "take"
    as_needed: bool = False
    stat: bool = False
    medicine_reference: bool = False
    unresolved: list[str] = Field(default_factory=list)


class Coding(Contract):
    system: str
    code: str
    display: str | None = None


class Extension(Contract):
    url: str
    valueCode: str | None = None
    valueString: str | None = None


class Concept(Contract):
    coding: list[Coding] | None = None
    text: str
    extension: list[Extension] | None = None


class Quantity(Contract):
    value: float = Field(gt=0, allow_inf_nan=False)
    unit: str
    system: str | None = None
    code: str | None = None


class Repeat(Contract):
    count: int | None = None
    frequency: int | None = None
    period: float | None = None
    periodUnit: str | None = None
    when: list[str] | None = None
    boundsDuration: Quantity | None = None


class Timing(Contract):
    repeat: Repeat


class DoseAndRate(Contract):
    doseQuantity: Quantity


class ExtensionPart(Contract):
    url: str
    valueCode: str | None = None
    valueString: str | None = None


class TranslationExtension(Contract):
    url: Literal["http://hl7.org/fhir/StructureDefinition/translation"]
    extension: list[ExtensionPart]


class PrimitiveMetadata(Contract):
    extension: list[TranslationExtension]


class Dosage(Contract):
    text: str
    patientInstruction: str
    patient_instruction_metadata: PrimitiveMetadata | None = Field(default=None, alias="_patientInstruction")
    timing: Timing | None = None
    route: Concept | None = None
    asNeededBoolean: bool | None = None
    doseAndRate: list[DoseAndRate] | None = None


class Reference(Contract):
    reference: str


class FHIRMedicationRequest(Contract):
    resourceType: Literal["MedicationRequest"] = "MedicationRequest"
    id: str = Field(pattern=r"^[A-Za-z0-9.-]{1,64}$")
    status: Literal["active","draft","unknown"]
    intent: Literal["order","proposal"]
    priority: Literal["routine","urgent","asap","stat"] | None = None
    medicationCodeableConcept: Concept
    subject: Reference
    authoredOn: str
    requester: Reference
    dosageInstruction: list[Dosage] = Field(min_length=1)
    language: Literal["en"] = "en"


class SafetyCheckResult(Contract):
    passed: bool
    risk_level: Literal["low","high","review"]
    mismatches: list[dict] = Field(default_factory=list)
    detected_issue_fhir: dict | None = None
    rule_score: float = Field(ge=0, le=1)
    semantic_score: float = Field(ge=0, le=1)
    semantic_method: str
    checked_text_sha256: str | None = None


Injection = Literal["wrong_dose","wrong_frequency","wrong_meal_timing","wrong_duration","wrong_action"]


class ProcessRequest(Contract):
    raw_text: str = Field(min_length=1, max_length=1500)
    inject_error: Injection | None = None

    @field_validator("raw_text")
    @classmethod
    def require_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter an English medication instruction")
        return value


class PipelineResponse(Contract):
    id: str
    original_text: str
    simplified_english: str
    kannada_formal: str | None
    kannada_colloquial: str | None
    extracted: ExtractedPrescription
    fhir_medication_request: FHIRMedicationRequest | None
    dosage_preview: Dosage
    fhir_context: str
    safety_result: SafetyCheckResult
    translation_method: str
    amr_guidance: dict | None
    audio_url: str | None
    audio_status: str
