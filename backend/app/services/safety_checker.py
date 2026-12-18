"""Two-pass comparison for a deliberately bounded Kannada instruction grammar.

The Kannada reader sees only the candidate. Unknown language, duplicated slots,
or missing action are explicit failures. All scores are diagnostic; no numeric
threshold can clear a mismatch.
"""
import hashlib
import os
import re
from functools import lru_cache
from decimal import Decimal
from unicodedata import normalize

from app.schemas import ExtractedPrescription, Injection, SafetyCheckResult
from app.services.fhir_mapper import build_dosage, detected_issue
from app.services.nlp_pipeline import extract, glossary
from app.services.transliterate import to_kannada

WORDS = dict(zip("ಒಂದು ಎರಡು ಮೂರು ನಾಲ್ಕು ಐದು ಆರು ಏಳು ಎಂಟು ಒಂಬತ್ತು ಹತ್ತು".split(), range(1, 11)))
NUMBER = r"(?:[0-9]+(?:\.[0-9]+)?|" + "|".join(WORDS) + ")"
DIGITS = str.maketrans("೦೧೨೩೪೫೬೭೮೯", "0123456789")
UNITS = {"ಮಾತ್ರೆ":"tablet", "ಮಾತ್ರೆಯನ್ನು":"tablet", "ಕ್ಯಾಪ್ಸೂಲ್":"capsule",
         "ಮಿಲಿಗ್ರಾಂ":"mg", "ಮೈಕ್ರೋಗ್ರಾಂ":"mcg", "ಗ್ರಾಂ":"g", "ಮಿಲಿಲೀಟರ್":"mL",
         "ಹನಿ":"drop", "ಪಫ್":"puff",
         # IndicTrans2 abbreviations (same unit, shorter spelling)
         "ಮಿಗ್ರಾಂ":"mg", "ಮಿ.ಗ್ರಾಂ":"mg", "ಮಿಲೀ":"mL",
         # plural / case forms and the alternative capsule spelling (dev-set review, Dec 2026)
         "ಮಾತ್ರೆಗಳು":"tablet", "ಮಾತ್ರೆಗಳನ್ನು":"tablet", "ಕ್ಯಾಪ್ಸುಲ್":"capsule",
         "ಕ್ಯಾಪ್ಸುಲ್ಗಳು":"capsule", "ಕ್ಯಾಪ್ಸುಲ್ಗಳನ್ನು":"capsule", "ಕ್ಯಾಪ್ಸೂಲ್ಗಳು":"capsule"}
MEALS = {"ಊಟಕ್ಕೆ ಮೊದಲು":"AC", "ಆಹಾರ ಸೇವಿಸುವ ಮೊದಲು":"AC", "ಊಟದ ನಂತರ":"PC",
         "ಆಹಾರ ಸೇವಿಸಿದ ನಂತರ":"PC", "ಆಹಾರದೊಂದಿಗೆ":"C", "ಊಟದೊಂದಿಗೆ":"C", "ಮಲಗುವ ಸಮಯದಲ್ಲಿ":"HS",
         # IndicTrans2 phrasings with the same meaning
         "ಆಹಾರದ ನಂತರ":"PC", "ಆಹಾರದ ಮೊದಲು":"AC", "ಊಟದ ಮೊದಲು":"AC", "ಆಹಾರಕ್ಕೆ ಮೊದಲು":"AC",
         "ಮಲಗುವ ಮುನ್ನ":"HS", "ಮಲಗುವ ಮೊದಲು":"HS"}
DAYPARTS = {"ಬೆಳಿಗ್ಗೆ":"morning", "ಮಧ್ಯಾಹ್ನ":"afternoon", "ಸಂಜೆ":"evening", "ರಾತ್ರಿ":"night"}
ACTIONS = {"ತೆಗೆದುಕೊಳ್ಳಿ":"take", "ನಿಲ್ಲಿಸಿ":"stop", "ತಾತ್ಕಾಲಿಕವಾಗಿ ನಿಲ್ಲಿಸಿ":"hold", "ಮುಂದುವರಿಸಿ":"continue",
           "ತೆಗೆದುಕೊಳ್ಳುವುದನ್ನು ನಿಲ್ಲಿಸಿ":"stop", "ತೆಗೆದುಕೊಳ್ಳುವುದನ್ನು ಮುಂದುವರಿಸಿ":"continue"}
# Grammatical particles that carry no clinical content (accusative marker after a drug name).
PARTICLES = ("ಅನ್ನು",)
ROUTES = {"ಬಾಯಿಯ ಮೂಲಕ":"oral", "ಚರ್ಮದ ಮೇಲೆ":"topical", "ಅಭಿಧಮನಿಯ ಮೂಲಕ":"intravenous",
          "ಚರ್ಮದ ಅಡಿಯಲ್ಲಿ":"subcutaneous", "ಉಸಿರಿನ ಮೂಲಕ":"inhalation"}
PRN = ("ಅಗತ್ಯವಿದ್ದಾಗ", "ಅವಶ್ಯಕತೆ ಇದ್ದಾಗ", "ಅಗತ್ಯಕ್ಕೆ ಅನುಗುಣವಾಗಿ", "ಅಗತ್ಯವಿರುವಂತೆ")
# Deliberately NOT accepted: "ಹಿಡಿದುಕೊಳ್ಳಿ" ("hold onto"), IndicTrans2's literal rendering of
# "hold the medicine". It means the opposite of pausing a drug, so it must stay unreadable.
STAT = ("ತಕ್ಷಣ", "ತಕ್ಷಣವೇ")
MEDICINE_REFERENCE = ("ಔಷಧವನ್ನು", "ಈ ಔಷಧವನ್ನು")
CLINICAL = ("drug_name","strength","form","dose_quantity","dose_unit","frequency_per_day",
            "timing_when","dayparts","duration_days")
SEMANTIC = ("action", "route", "as_needed", "stat", "medicine_reference")
FLAGS = ("as_needed", "stat", "medicine_reference")
UNITS_EN = {"millilitre":"mL", "microgram":"mcg", "milligram":"mg", "gram":"g", "puff":"puff", "drop":"drop"}
ROUTES_EN = {"orally":"oral","topical":"topical","intravenous":"intravenous",
             "subcutaneous":"subcutaneous","inhalation":"inhalation"}
METHOD = "Independent Kannada grammar + bilingual action, route and condition back-translation"


def alt(items):
    return "(?:" + "|".join(re.escape(x) for x in sorted(items, key=len, reverse=True)) + ")"


def number(word):
    return float(WORDS[word]) if word in WORDS else float(word)


def loses_numeric_precision(text):
    literals = re.findall(r"(?<!\w)\d+(?:\.\d+)?", text)
    return any(Decimal(raw) != Decimal(format(float(raw), ".12g")) for raw in literals)


@lru_cache(maxsize=1)
def vocabulary():
    entries = glossary()
    drugs = {x["kannada"]: x["english"] for x in entries.values() if x["category"] == "drug"}
    forms = {x["kannada"]: x["english"] for x in entries.values() if x["category"] == "form"}
    units = dict(UNITS)
    routes = dict(ROUTES)
    for term, unit in UNITS_EN.items():
        units[entries[term]["kannada"]] = unit
    for term, route in ROUTES_EN.items():
        routes[entries[term]["kannada"]] = route
    meals = dict(MEALS)
    for term, code in (("before food","AC"),("after food","PC"),("at bedtime","HS"),("with food","C")):
        meals[entries[term]["kannada"]] = code
    return drugs, forms, units, routes, meals


@lru_cache(maxsize=1)
def grammar():
    drugs, forms, units, routes, meals = vocabulary()
    day = alt(DAYPARTS)
    patterns = {
        "strength": rf"(?:ಔಷಧದ ಸಾಮರ್ಥ್ಯ (?P<n>{NUMBER}) (?P<u>{alt(units)})|"
                    rf"\( ?(?:ಶಕ್ತಿ|ಸಾಮರ್ಥ್ಯ|ಬಲ) (?P<n2>{NUMBER}) (?P<u2>{alt(units)}) ?\))",
        "frequency_per_day": rf"(?:ದಿನಕ್ಕೆ|ಪ್ರತಿದಿನ) (?:(?P<n>{NUMBER}) ಬಾರಿ|(?P<once>ಒಮ್ಮೆ))",
        "duration_days": rf"(?P<n>{NUMBER}) ದಿನ(?:ಗಳವರೆಗೆ|ಗಳ ಕಾಲ|ದವರೆಗೆ)",
        "dose_quantity": rf"ಪ್ರತಿ (?:ಬಾರಿ|ಡೋಸ್ಗೆ|ಡೋಸಿಗೆ) (?P<n>{NUMBER})",
        "particle": alt(PARTICLES),
        "dose": rf"(?P<n>{NUMBER}) (?P<u>{alt(units)})",
        "dayparts": rf"{day}(?:(?:, | ಮತ್ತು ){day})*",
        "unlisted_drug": r"(?P<kn>[\u0C80-\u0CFF][\u0C80-\u0CFF ]*?) \((?P<en>[A-Za-z][A-Za-z0-9 .+-]{0,39})\)",
        "drug_name": alt(drugs), "timing_when": alt(meals), "route": alt(routes),
        "action": alt(ACTIONS), "as_needed":alt(PRN), "form":alt(forms),
        "stat": alt(STAT), "medicine_reference": alt(MEDICINE_REFERENCE),
    }
    return [(key, re.compile(expr + r"(?=$|[\s,.।])")) for key, expr in patterns.items()]


def read_kannada(candidate):
    text = normalize("NFC", candidate).translate(DIGITS).strip()
    values = {key: None for key in (*CLINICAL, *SEMANTIC)}
    values.update(timing_when=[], dayparts=[], **{flag: False for flag in FLAGS})
    unresolved = []
    if loses_numeric_precision(text):
        return values, ["Candidate number exceeds supported exact precision"]
    seen = set()
    drugs, forms, units, routes, meals = vocabulary()
    position = 0
    while position < len(text):
        if text[position] in " ,\t":
            position += 1
            continue
        if text[position:] in (".", "।"):
            break
        for field, expression in grammar():
            hit = expression.match(text, position)
            if hit and field == "unlisted_drug" and to_kannada(hit["en"]) != hit["kn"]:
                hit = None  # brackets must hold the exact name the Kannada spells
            if hit:
                break
        else:
            unresolved.append("Unrecognized Kannada or unsupported clause at: " + text[position:position+100])
            break
        phrase = hit.group()
        position = hit.end()
        if field == "particle":
            continue
        if field == "unlisted_drug":
            if "drug_name" in seen:
                unresolved.append("Duplicate or ambiguous candidate drug_name")
            seen.add("drug_name")
            values["drug_name"] = hit["en"]
            continue
        if field == "timing_when":
            code = meals[phrase]
            if code in values[field]:
                unresolved.append("Duplicate meal/timing cue")
            values[field].append(code)
            continue
        slot = "dose_quantity" if field == "dose" else field
        if slot in seen:
            unresolved.append("Duplicate or ambiguous candidate " + slot)
        seen.add(slot)
        if field == "dose":
            values["dose_quantity"] = number(hit["n"])
            values["dose_unit"] = units[hit["u"]]
        elif field == "strength":
            n, u = (hit["n"], hit["u"]) if hit["n"] else (hit["n2"], hit["u2"])
            values[field] = f"{number(n):g} {units[u]}"
        elif field == "frequency_per_day":
            values[field] = 1.0 if hit["once"] else number(hit["n"])
        elif field in ("duration_days","dose_quantity"):
            values[field] = number(hit["n"])
        elif field == "dayparts":
            values[field] = [DAYPARTS[word] for word in re.split(r", | ಮತ್ತು ", phrase)]
        elif field in FLAGS:
            values[field] = True
        else:
            values[field] = {"action":ACTIONS,"route":routes,"drug_name":drugs,"form":forms}[field][phrase]
    if values["form"] is None and values["dose_unit"] in {"tablet", "capsule"}:
        values["form"] = values["dose_unit"]
    return values, unresolved


def difference(field, expected, actual, stage):
    label = {"frequency_per_day":"Frequency", "dose_quantity":"Dose", "duration_days":"Duration",
             "timing_when":"Timing", "as_needed":"As-needed condition", "action":"Action polarity",
             "stat":"Immediate (STAT) dose", "medicine_reference":"Medicine reference"}.get(field, field.replace("_"," ").capitalize())
    def display(value):
        if value is None or value == []:
            return "unspecified"
        if isinstance(value, list):
            return ", ".join(value)
        if isinstance(value, float):
            return f"{value:g}"
        return str(value)
    suffix = "/day" if field == "frequency_per_day" else ""
    return {"field":field,"expected":expected,"actual":actual,"stage":stage,
            "message":f"{label} mismatch: expected {display(expected)}{suffix}, got {display(actual)}{suffix}"}


def same(key, a, b):
    if key == "timing_when":
        return sorted(a) == sorted(b)
    return a == b


def source_facts(rx):
    """Use FHIR Dosage values where structured, retain source-only qualifiers."""
    values = rx.model_dump()
    dosage = build_dosage(rx)
    if dosage.doseAndRate:
        quantity = dosage.doseAndRate[0].doseQuantity
        values.update(dose_quantity=quantity.value, dose_unit=quantity.unit)
    if dosage.timing:
        repeat = dosage.timing.repeat
        if repeat.frequency is not None and repeat.period == 1 and repeat.periodUnit == "d":
            values["frequency_per_day"] = repeat.frequency
        if repeat.boundsDuration:
            values["duration_days"] = repeat.boundsDuration.value
    return values


@lru_cache(maxsize=1)
def _load_nli(model_dir):
    from transformers import AutoTokenizer, AutoModelForSequenceClassification
    tok = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(model_dir, local_files_only=True).eval()
    entail = next(int(i) for i, label in model.config.id2label.items() if label.lower() == "entailment")
    return tok, model, entail


def nli_agrees(source, candidate, model_dir):
    import torch
    tok, model, entail = _load_nli(model_dir)
    inputs = tok([source,candidate], [candidate,source], padding=True, return_tensors="pt")
    if inputs.input_ids.shape[1] > 512:
        return False, 0.0
    with torch.inference_mode():
        probs = model(**inputs).logits.softmax(dim=1)[:, entail]
    score = float(probs.min())
    return score >= 0.90, score


def check(rx: ExtractedPrescription, simplified: str, candidate: str) -> SafetyCheckResult:
    digest = hashlib.sha256(candidate.encode("utf-8")).hexdigest()
    errors = []
    method = METHOD
    unresolved = list(rx.unresolved)
    if "HS" in rx.timing_when and (rx.frequency_per_day or 0) > 1:
        unresolved.append("Multiple administrations per day tied only to bedtime need pharmacist review")
    if loses_numeric_precision(rx.raw_text) or loses_numeric_precision(simplified):
        unresolved.append("English number cannot be represented exactly by the current renderer")
    if unresolved:
        errors.append({"field":"source","stage":"extraction","message":"; ".join(unresolved)})
        rule_score = semantic_score = 0.0
    else:
        source = source_facts(rx)
        english = extract(simplified)
        if english.unresolved:
            errors.append({"field":"coverage","stage":"simplification","message":"; ".join(english.unresolved)})
        for key in (*CLINICAL, *SEMANTIC):
            other = getattr(english, key)
            if not same(key, source[key], other):
                errors.append(difference(key, source[key], other, "simplification"))
        facts, unknown = read_kannada(candidate)
        for field in CLINICAL:
            # Unread text may contain a seemingly omitted field. Never infer a
            # localized deletion from an incomplete parse.
            if unknown and facts[field] in (None, []):
                continue
            if not same(field, source[field], facts[field]):
                errors.append(difference(field, source[field], facts[field], "kannada"))
        rule_score = max(0., 1. - len(errors)/len(CLINICAL))
        semantic_errors = []
        for field in SEMANTIC:
            if unknown and facts[field] in (None, False):
                continue
            if not same(field, source[field], facts[field]):
                semantic_errors.append(difference(field, source[field], facts[field], "back_translation"))
        if unknown:
            semantic_errors.append({"field":"coverage","stage":"back_translation","message":"; ".join(unknown)})
        semantic_score = max(0., 1. - len(semantic_errors)/(len(SEMANTIC)+1))
        errors.extend(semantic_errors)
        model_dir = os.getenv("KANNADA_NLI_MODEL_DIR")
        if model_dir and not errors:
            method += " + local bidirectional NLI"
            try:
                agrees_en, score_en = nli_agrees(rx.raw_text, simplified, model_dir)
                agrees_kn, score_kn = nli_agrees(rx.raw_text, candidate, model_dir)
                semantic_score = min(score_en, score_kn)
                if not (agrees_en and agrees_kn):
                    errors.append({"field":"meaning","stage":"nli","message":"Bidirectional entailment unresolved"})
            except (ImportError, OSError, ValueError, RuntimeError, StopIteration) as exc:
                semantic_score = 0.
                errors.append({"field":"meaning","stage":"nli","message":"Required NLI unavailable: "+type(exc).__name__})
    issue = detected_issue(digest[:32], errors) if errors else None
    review_only = all(e["field"] in {"coverage","source","meaning"} for e in errors)
    return SafetyCheckResult(passed=not errors, risk_level=("review" if review_only else "high") if errors else "low",
        mismatches=errors, rule_score=rule_score, semantic_score=semantic_score, semantic_method=method,
        detected_issue_fhir=issue, checked_text_sha256=digest if not errors else None)


def inject(candidate: str, mode: Injection | None) -> str:
    if mode is None:
        return candidate
    words = {"wrong_frequency": ("frequency_per_day","ದಿನಕ್ಕೆ ಮೂರು ಬಾರಿ"),
             "wrong_duration": ("duration_days","9 ದಿನಗಳವರೆಗೆ"),
             "wrong_dose": ("dose","3 ಮಾತ್ರೆ"),
             "wrong_meal_timing": ("timing_when","ಊಟಕ್ಕೆ ಮೊದಲು"),
             "wrong_action": ("action","ನಿಲ್ಲಿಸಿ")}
    field, fallback = words[mode]
    # Walk complete phrases so a dose edit cannot match the numeric substring
    # inside a product-strength phrase. Unreadable candidates get an added cue.
    position = 0
    while position < len(candidate):
        if candidate[position] in " ,\t":
            position += 1
            continue
        for key, pattern in grammar():
            match = pattern.match(candidate, position)
            if match:
                break
        else:
            break
        position = match.end()
        if key == field or (mode == "wrong_dose" and key == "dose_quantity"):
            if mode == "wrong_meal_timing":
                replacement = "ಊಟದ ನಂತರ" if vocabulary()[4][match.group()] == "AC" else "ಊಟಕ್ಕೆ ಮೊದಲು"
            elif mode == "wrong_frequency" and match["once"]:
                replacement = "ದಿನಕ್ಕೆ ಎರಡು ಬಾರಿ"
            elif mode == "wrong_action":
                # Flip polarity: take/continue become stop; stop/hold become take.
                replacement = "ನಿಲ್ಲಿಸಿ" if ACTIONS[match.group()] in ("take", "continue") else "ತೆಗೆದುಕೊಳ್ಳಿ"
            else:
                n = number(match["n"].translate(DIGITS))
                value = {1:"ಎರಡು", 2:"ಮೂರು", 3:"ನಾಲ್ಕು"}.get(n, "1") if mode == "wrong_frequency" else f"{n+1:g}"
                a,b = match.span("n")
                return candidate[:a] + value + candidate[b:]
            return candidate[:match.start()] + replacement + candidate[match.end():]
    return fallback + ", " + candidate
