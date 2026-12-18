"""Bounded English SIG parser. Leftover clinical text is exposed for review."""
import json
import re
from functools import lru_cache
from pathlib import Path

from app.schemas import ExtractedPrescription


GLOSSARY = Path(__file__).resolve().parents[3] / "data" / "kannada_medical_glossary.json"
NUMBERS = dict(zip("one two three four five six seven eight nine ten".split(), range(1, 11)))
NUMBER = r"(?:\d+(?:\.\d+)?|" + "|".join(NUMBERS) + ")"
DOSE_UNITS = {"tablet": "tablet", "tab": "tablet", "capsule": "capsule", "cap": "capsule",
              "puff": "puff", "drop": "drop", "ml": "mL"}
MASS = {"mcg": "mcg", "mg": "mg", "g": "g"}
FREQUENCIES = {1: "once daily", 2: "twice daily", 3: "three times daily", 4: "four times daily"}
# Indian dose-slot notation: morning-afternoon-night, or morning-afternoon-evening-night.
SLOT_NAMES = {3: ("morning", "afternoon", "night"), 4: ("morning", "afternoon", "evening", "night")}


@lru_cache(maxsize=1)
def glossary() -> dict[str, dict]:
    records = json.loads(GLOSSARY.read_text(encoding="utf-8"))["entries"]
    return {item["english"].casefold(): item for item in records}


@lru_cache(maxsize=1)
def drug_aliases() -> dict[str, str]:
    names = {key: row["english"] for key, row in glossary().items() if row["category"] == "drug"}
    names.update({"amox": "Amoxicillin", "asa": "Aspirin", "lasix": "Furosemide"})
    return names


def is_listed(name: str | None) -> bool:
    return bool(name) and name.casefold() in drug_aliases()


def display_name(name: str) -> str:
    """Unlisted names (read from a prescription's name column) stay marked: [Sinarest]."""
    return name if is_listed(name) else f"[{name}]"


UNLISTED_NAME = re.compile(r"[A-Za-z][A-Za-z0-9 .+-]{0,39}")


def _number(word: str) -> float:
    return float(NUMBERS[word]) if word in NUMBERS else float(word)


def format_number(number: float) -> str:
    return format(number, ".12g")


def extract(text: str) -> ExtractedPrescription:
    rx = ExtractedPrescription(raw_text=text)
    work = text.lower().strip()

    def take(pattern: str) -> list[re.Match]:
        nonlocal work
        matches = list(re.finditer(r"(?<![\w.])(?:" + pattern + r")(?![\w.]\w|\w)", work))
        for match in reversed(matches):
            work = work[:match.start()] + " " * (match.end() - match.start()) + work[match.end():]
        return matches

    def singleton(pattern: str, label: str) -> re.Match | None:
        found = take(pattern)
        if len(found) > 1:
            rx.unresolved.append("Multiple " + label + " expressions")
        return found[0] if found else None

    if len(text) > 1500:
        rx.unresolved.append("Instruction exceeds supported length")
        return rx
    if re.search(r"[\n;]|(?:\b(?:if|unless|then|except|or|instead|not|every other)\b)", work):
        rx.unresolved.append("Condition, negation, phase or multiple orders need review")
    if re.search(r"(?:\d\s*[/–]\s*\d|(?<![\w-])[-+]\s*\d)", work):
        rx.unresolved.append("Range, signed or fractional dose needs review")
    # "the medicine" / "this tablet" refers to the current medicine without naming it.
    reference = singleton(r"(?:the|this|your|these)\s+(?:medicines?|medications?|tablets?|drugs?|pills?)",
                          "medicine reference")
    aliases = drug_aliases()
    # "[Name]" marks a medicine name taken verbatim from a prescription's name column.
    drug = singleton(r"\[[^\]\n]{1,40}\]", "medicine")
    if drug:
        raw = text.strip()[drug.start() + 1:drug.end() - 1].strip()
        if UNLISTED_NAME.fullmatch(raw):
            rx.drug_name = aliases.get(raw.casefold(), raw)
        else:
            rx.unresolved.append("Unsupported characters in medicine name")
    else:
        names = sorted(aliases, key=len, reverse=True)
        drug = singleton("|".join(map(re.escape, names)), "medicine")
        if drug:
            rx.drug_name = aliases[drug.group()]
    action = singleton(r"take|(?:stop|hold|continue)(?:\s+taking)?", "action")
    if action:
        rx.action = action.group().split()[0]
    if reference:
        # A named drug already identifies the medicine; the phrase adds nothing.
        rx.medicine_reference = rx.drug_name is None
    if singleton(r"stat|immediately", "urgency"):
        rx.stat = True
    days = singleton(r"(?:for\s+|x\s*)(?P<count>" + NUMBER + r")\s*(?:days?|d)", "duration")
    if days:
        value = _number(days["count"])
        if value > 0 and value.is_integer() and value <= 3650:
            rx.duration_days = int(value)
        else:
            rx.unresolved.append("Unsupported duration")
    slots = singleton(r"[0-4](?:-[0-4]){2,3}", "schedule")
    if slots:
        counts = [int(x) for x in slots.group().split("-")]
        used = {c for c in counts if c}
        if len(used) != 1:
            rx.unresolved.append("Dose slots with zero or unequal amounts need review")
        else:
            rx.dayparts = [name for name, c in zip(SLOT_NAMES[len(counts)], counts) if c]
            rx.frequency_per_day = len(rx.dayparts)
            rx.dose_quantity = float(used.pop())
    part = r"(?:morning|afternoon|evening|night)"
    daypart = singleton(r"(?:(?:in the|at)\s+)?" + part + r"(?:(?:,\s*|,?\s+and\s+)" + part + r")*", "daypart")
    if daypart:
        if rx.dayparts:
            rx.unresolved.append("Repeated schedule slots")
        rx.dayparts = re.findall(r"morning|afternoon|evening|night", daypart.group())
    freq_patterns = {
        1: r"once (?:a day|daily)|every day|daily|od|qd",
        2: r"twice (?:a day|daily)|two times (?:a day|daily)|bd|bid",
        3: r"three times (?:a day|daily)|tds|tid",
        4: r"four times (?:a day|daily)|qid",
    }
    # Match the longest frequency phrase first so "daily" cannot shadow it.
    freq_rx = "|".join(f"(?P<f{value}>{freq_patterns[value]})" for value in (4, 3, 2, 1))
    freq = singleton(freq_rx, "frequency")
    if freq:
        value = int(freq.lastgroup[1:])
        if rx.frequency_per_day is not None and rx.frequency_per_day != value:
            rx.unresolved.append("Conflicting frequencies")
        rx.frequency_per_day = value
    for code, pattern in (("AC", r"before (?:food|meals?)|ac"), ("PC", r"after (?:food|meals?)|pc"),
                          ("C", r"with (?:food|meals?)"), ("HS", r"at bedtime|hs")):
        if singleton(pattern, "timing"):
            rx.timing_when.append(code)
    if len(set(rx.timing_when) & {"AC", "PC", "C"}) > 1:
        rx.unresolved.append("Conflicting meal timings")
    if singleton(r"as needed|when needed|prn|sos", "as-needed"):
        rx.as_needed = True
    for label, pattern in (("oral", r"orally|by mouth|po|oral"),
                           ("topical", r"topically|topical"), ("intravenous", r"intravenous(?:ly)?|iv"),
                           ("subcutaneous", r"subcutaneous(?:ly)?|sc"), ("inhalation", r"by inhalation")):
        if singleton(pattern, "route"):
            if rx.route:
                rx.unresolved.append("Multiple routes")
            rx.route = label
    # The controlled rewrite labels strength. English "take X 500 mg" alone
    # cannot distinguish product strength from the amount administered.
    mass_rx = r"(?P<amount>" + NUMBER + r")\s*(?P<unit>mcg|mg|g)"
    for match in take(mass_rx):
        value = _number(match["amount"])
        unit = MASS[match["unit"]]
        before = text.strip().lower()[:match.start()]
        between = before[drug.end():] if drug and drug.end() <= match.start() else None
        labeled = between is not None and between.strip(" (") == "strength"
        product = between is not None and (not between.strip(" (") or labeled)
        if labeled:
            work = work[:drug.end()] + " " * len(between) + work[match.start():]
        if drug and match.end() <= drug.start():
            connector = text.strip().lower()[match.end():drug.start()]
            if connector.strip() == "of":
                work = work[:match.end()] + " " * len(connector) + work[drug.start():]
        if product and action and not labeled:
            tail = text.strip().lower()[match.end():]
            if not slots and not re.search(r"\b(?:tablets?|capsules?|syrup|solution|injection|tabs?|caps?)\b", tail):
                rx.unresolved.append("Mass after a named medicine could be strength or administered dose")
        if product and not rx.strength:
            rx.strength = format_number(value) + " " + unit
        elif rx.dose_quantity is None:
            rx.dose_quantity, rx.dose_unit = value, unit
        else:
            rx.unresolved.append("Multiple strengths or doses")
    dose = singleton(r"(?P<amount>" + NUMBER + r")\s*(?P<unit>tablets?|tabs?|capsules?|caps?|puffs?|drops?|ml|per dose)", "dose")
    if dose:
        value = _number(dose["amount"])
        if rx.dose_quantity is not None and (rx.dose_unit is not None or rx.dose_quantity != value):
            rx.unresolved.append("Conflicting doses")
        rx.dose_quantity = value
        if dose["unit"] != "per dose":
            rx.dose_unit = DOSE_UNITS[dose["unit"].rstrip("s")]
    form = singleton(r"tablet|tab|capsule|cap|syrup|solution|injection", "product form")
    if form:
        rx.form = DOSE_UNITS.get(form.group(), form.group())
    elif rx.dose_unit in {"tablet", "capsule"}:
        rx.form = rx.dose_unit
    if rx.dose_quantity is not None and not (0 < rx.dose_quantity <= 100000):
        rx.unresolved.append("Unsupported dose quantity")
        rx.dose_quantity = None
        rx.dose_unit = None
    if rx.strength and not (0 < float(rx.strength.split()[0]) <= 100000):
        rx.unresolved.append("Unsupported product strength")
    # Only presentation punctuation is ignorable. Retain operators and unknown words.
    residue = re.sub(r"[\s,().]+", " ", work).strip()
    if residue:
        rx.unresolved.append("Unrecognized instruction fragment: " + residue[:160])
    if rx.stat and ((rx.frequency_per_day or 0) > 1 or rx.duration_days or rx.as_needed):
        rx.unresolved.append("STAT (single immediate dose) combined with a repeating schedule needs review")
    if rx.medicine_reference and rx.action == "take":
        rx.unresolved.append("Unnamed medicine needs a drug name before a take instruction")
    if not any((rx.dose_quantity, rx.frequency_per_day, rx.timing_when, rx.as_needed, rx.stat,
                rx.action in {"stop", "hold", "continue"} and (rx.drug_name or rx.medicine_reference))):
        rx.unresolved.append("No supported administration instruction")
    return rx


def simplify(rx: ExtractedPrescription) -> str:
    if rx.unresolved:
        return rx.raw_text
    strength_label = f"(strength {rx.strength})" if rx.strength else None
    product = " ".join(filter(None, [(display_name(rx.drug_name) if rx.drug_name else None)
                                     or ("the medicine" if rx.medicine_reference else None),
                        strength_label, rx.form if rx.form != rx.dose_unit else None]))
    parts = [rx.action.capitalize() + (" " + product if product else "")]
    if rx.dose_quantity is not None:
        unit = rx.dose_unit or "per dose"
        if rx.dose_quantity != 1 and unit in {"tablet", "capsule", "drop", "puff"}:
            unit += "s"
        if rx.dose_unit in MASS and rx.drug_name and not rx.strength:
            parts[0] = f"{rx.action.capitalize()} {format_number(rx.dose_quantity)} {unit} of {product}"
        else:
            parts.append(f"{format_number(rx.dose_quantity)} {unit}")
    if rx.frequency_per_day:
        parts.append(FREQUENCIES.get(rx.frequency_per_day, f"{rx.frequency_per_day} times daily"))
    if rx.dayparts:
        parts.append(", ".join(rx.dayparts[:-1]) + " and " + rx.dayparts[-1]
                     if len(rx.dayparts) > 1 else rx.dayparts[0])
    parts.extend({"AC":"before food","PC":"after food","C":"with food","HS":"at bedtime"}[k] for k in rx.timing_when)
    if rx.route:
        parts.append({"oral":"by mouth","topical":"topically","intravenous":"intravenously",
                      "subcutaneous":"subcutaneously","inhalation":"by inhalation"}[rx.route])
    if rx.duration_days:
        parts.append(f"for {rx.duration_days} " + ("day" if rx.duration_days == 1 else "days"))
    if rx.as_needed:
        parts.append("as needed")
    if rx.stat:
        parts.append("immediately")
    result = ", ".join(parts)
    return result.replace(rx.action.capitalize() + ", ", rx.action.capitalize() + " ", 1) + "."
