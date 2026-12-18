"""Read labeled medicine tables and bounded English prescription lines."""
import re
from statistics import median

from app.services.nlp_pipeline import drug_aliases, extract, is_listed, simplify
from app.services.safety_checker import check
from app.services.translator import translate

HEADERS = {
    "name": {"nameofmedicine", "medicinename", "medication", "medicine", "drugname", "drug"},
    "frequency": {"frequency", "freq"}, "duration": {"duration", "days"},
    "instruction": {"instruction", "instructions", "mealtiming", "timing"},
    "quantity": {"totalquantity", "quantitydispensed", "totalqty", "qty", "quantity"},
    "dose": {"dose", "doseperadministration", "dosage"},
    "remarks": {"remarks", "notes"}, "number": {"sl", "si", "sno", "slno", "sino", "no"},
}
FREQUENCY = {
    "bid": ("Twice daily", "ದಿನಕ್ಕೆ ಎರಡು ಬಾರಿ"), "bd": ("Twice daily", "ದಿನಕ್ಕೆ ಎರಡು ಬಾರಿ"),
    "tds": ("Three times daily", "ದಿನಕ್ಕೆ ಮೂರು ಬಾರಿ"), "tid": ("Three times daily", "ದಿನಕ್ಕೆ ಮೂರು ಬಾರಿ"),
    "qid": ("Four times daily", "ದಿನಕ್ಕೆ ನಾಲ್ಕು ಬಾರಿ"), "hs": ("At bedtime", "ಮಲಗುವ ಸಮಯದಲ್ಲಿ"),
    "oncedaily": ("Once daily", "ದಿನಕ್ಕೆ ಒಂದು ಬಾರಿ"), "twicedaily": ("Twice daily", "ದಿನಕ್ಕೆ ಎರಡು ಬಾರಿ"),
}
MEAL = {
    "aftermeal": ("After food", "ಊಟದ ನಂತರ"), "afterfood": ("After food", "ಊಟದ ನಂತರ"),
    "beforemeal": ("Before food", "ಊಟಕ್ಕೆ ಮೊದಲು"), "beforefood": ("Before food", "ಊಟಕ್ಕೆ ಮೊದಲು"),
    "withfood": ("With food", "ಊಟದೊಂದಿಗೆ"), "pc": ("After food", "ಊಟದ ನಂತರ"),
    "ac": ("Before food", "ಊಟಕ್ಕೆ ಮೊದಲು"),
}
LABELS = {"frequency":"Frequency", "duration":"Duration", "instruction":"Instructions",
          "quantity":"Total quantity supplied", "dose":"Dose per administration", "remarks":"Remarks"}
UNREADABLE_FIELD = {
    "frequency": "ಔಷಧವನ್ನು ಎಷ್ಟು ಬಾರಿ ತೆಗೆದುಕೊಳ್ಳಬೇಕು ಎಂಬುದನ್ನು ಮೂಲ ಚೀಟಿಯಲ್ಲಿ ಪರಿಶೀಲಿಸಿ.",
    "duration": "ಔಷಧವನ್ನು ಎಷ್ಟು ದಿನ ತೆಗೆದುಕೊಳ್ಳಬೇಕು ಎಂಬುದನ್ನು ಮೂಲ ಚೀಟಿಯಲ್ಲಿ ಪರಿಶೀಲಿಸಿ.",
    "instruction": "ಔಷಧ ತೆಗೆದುಕೊಳ್ಳುವ ಸೂಚನೆಯನ್ನು ಮೂಲ ಚೀಟಿಯಲ್ಲಿ ಪರಿಶೀಲಿಸಿ.",
    "dose": "ಪ್ರತಿ ಬಾರಿಯ ಪ್ರಮಾಣವನ್ನು ಮೂಲ ಚೀಟಿಯಲ್ಲಿ ಪರಿಶೀಲಿಸಿ.",
    "quantity": "ಒಟ್ಟು ನೀಡಿದ ಪ್ರಮಾಣವನ್ನು ಮೂಲ ಚೀಟಿಯಲ್ಲಿ ಪರಿಶೀಲಿಸಿ.",
    "remarks": "ಔಷಧದ ಹೆಚ್ಚುವರಿ ಸೂಚನೆಯನ್ನು ಮೂಲ ಚೀಟಿಯಲ್ಲಿ ಪರಿಶೀಲಿಸಿ.",
}
NEEDS_REVIEW = "ಔಷಧದ ಪೂರ್ಣ ಸೂಚನೆಯನ್ನು ಖಚಿತಪಡಿಸಿಕೊಳ್ಳಲು ಔಷಧ ತಜ್ಞರನ್ನು ಕೇಳಿ."
START = re.compile(r"^(?:\d+[.)]\s*|[-•]\s*)?(?:take\b|hold\b|stop\b|continue\b|tab(?:let)?\b|cap(?:sule)?\b)", re.I)
SECTION = re.compile(r"^(?:other advice|follow[ -]?up|signature|doctor.s signature|investigations?|diagnosis|chief complaint)\b", re.I)
DOCUMENT_HEADINGS = re.compile(
    r"\b(?:prescription\s*slip|registration\s*no|patient(?:['’]s)?\s+name|"
    r"chief\s+complaint|past\s+history|general\s+examination|name\s*of\s*medicine|"
    r"total\s*quantity)\b", re.I)


def looks_like_document(text):
    return len({compact(heading) for heading in DOCUMENT_HEADINGS.findall(text)}) >= 2


def compact(text):
    return re.sub(r"\s+", "", text.casefold().strip())


def header(text):
    token = re.sub("[^a-z]", "", text.lower())
    return next((key for key, names in HEADERS.items() if token in names), None)


TIMES_A_DAY = {"bid": 2, "bd": 2, "twicedaily": 2, "tds": 3, "tid": 3, "qid": 4, "hs": 1, "oncedaily": 1,
               "od": 1}


def medicine_name(raw):
    """'TAB SINAREST' -> ('Sinarest', 'tablet', None); 'CIPMOX500MG' -> ('Cipmox', None, '500 mg')."""
    text = re.sub(r"\s+", " ", raw).strip()
    form = None
    prefix = re.match(r"(?i)^(tab(?:let)?s?|cap(?:sule)?s?|syp|syrup)\.?\s+", text)
    if prefix:
        form = "capsule" if prefix[1].lower().startswith("cap") else "tablet" if prefix[1].lower().startswith("tab") else None
        text = text[prefix.end():]
    strength = None
    mass = re.search(r"(?i)\s*(\d+(?:\.\d+)?)\s*(mcg|mg|g)\b\.?$", text)
    if mass:
        strength = f"{mass[1]} {mass[2].lower()}"
        text = text[:mass.start()].strip()
    words = [w if (len(w) <= 4 and w.isupper()) or any(c.isdigit() for c in w) else w.capitalize()
             for w in text.split()]
    return " ".join(words), form, strength


def calculated_dose(values):
    """Dose each time = total quantity / (times a day x days), only when it divides exactly."""
    times = TIMES_A_DAY.get(compact(values.get("frequency", "")))
    days = re.fullmatch(r"([1-9]\d{0,2})\s*(?:day[s]?|d)", values.get("duration", "").strip(), re.I)
    amount = re.fullmatch(r"([1-9]\d{0,3})\s*(tablet|capsule)s?", values.get("quantity", "").strip(), re.I)
    if not (times and days and amount):
        return None
    total, per_day = int(amount[1]), times * int(days[1])
    if total % per_day or not 1 <= total // per_day <= 4:
        return None
    return total // per_day, amount[2].lower(), f"{total} ÷ ({times} a day × {days[1]} days)"


def table_row(cells):
    values = {k: " ".join(c["text"] for c in parts) for k, parts in cells.items()}
    fields, issues, schedule = [], [], []
    for key, label in LABELS.items():
        value = values.get(key, "")
        if not value:
            continue
        phrase = None
        if key == "frequency":
            phrase = FREQUENCY.get(compact(value))
        elif key == "instruction":
            phrase = MEAL.get(compact(value).removesuffix("s"))
        elif key == "duration":
            days = re.fullmatch(r"([1-9]\d{0,2})\s*(?:day[s]?|d)", value, re.I)
            if days:
                phrase = (f"For {days[1]} " + ("day" if days[1] == "1" else "days"),
                          "ಒಂದು ದಿನದವರೆಗೆ" if days[1] == "1" else f"{days[1]} ದಿನಗಳವರೆಗೆ")
        elif key in {"quantity", "dose"}:
            amount = re.fullmatch(r"([1-9]\d{0,3})\s*(tablet|capsule)s?", value, re.I)
            if amount:
                unit = "ಮಾತ್ರೆ" if amount[2].lower() == "tablet" else "ಕ್ಯಾಪ್ಸೂಲ್"
                phrase = (f"{amount[1]} {amount[2].lower()}" + ("s" if amount[1] != "1" else ""),
                          f"{amount[1]} {unit}")
        if phrase and key in {"frequency", "duration", "instruction"}:
            schedule.append(phrase[1])
        if not phrase and key != "quantity":
            issues.append((f"Check the original {label.lower()} wording.", UNREADABLE_FIELD[key]))
        fields.append({"label":label, "source":value, "english":phrase[0] if phrase else value,
                       "kannada":phrase[1] if phrase else None})
    derived = None
    if not values.get("dose"):
        derived = calculated_dose(values)
        if derived:
            count, unit, working = derived
            unit_kn = "ಮಾತ್ರೆ" if unit == "tablet" else "ಕ್ಯಾಪ್ಸೂಲ್"
            fields.append({"label": "Dose per administration (calculated)", "source": working,
                           "english": f"{count} {unit}" + ("s" if count != 1 else "") + f" each time = {working}",
                           "kannada": f"ಪ್ರತಿ ಬಾರಿ {count} {unit_kn}"})
        else:
            issues.append(("The dose per administration was not identified. Check the original or ask your pharmacist.",
                           "ಪ್ರತಿ ಬಾರಿಯ ಪ್ರಮಾಣ ಸ್ಪಷ್ಟವಾಗಿಲ್ಲ. ಮೂಲ ಔಷಧ ಚೀಟಿಯನ್ನು ನೋಡಿ ಅಥವಾ ಔಷಧ ತಜ್ಞರನ್ನು ಕೇಳಿ."))
    if not values.get("name") or not fields:
        issues.append(("The reader could not identify all parts of this row.",
                       "ಈ ಔಷಧದ ಎಲ್ಲ ವಿವರಗಳು ಸ್ಪಷ್ಟವಾಗಿಲ್ಲ."))
    # Low OCR confidence is a warning, not a block: the person confirms the row against the
    # original before it is processed, and the full safety gate still runs afterwards.
    advisories = []
    if any(c["score"] < .8 for k, parts in cells.items() if k != "number" for c in parts):
        advisories.append(("Some print was difficult to read. Compare this row with the original before you press Process.",
                           "ಕೆಲವು ಅಕ್ಷರಗಳು ಸ್ಪಷ್ಟವಾಗಿಲ್ಲ. ಮೂಲ ಔಷಧ ಚೀಟಿಯೊಂದಿಗೆ ಹೋಲಿಸಿ."))
    result = {"medicine":values.get("name") or "ಔಷಧದ ಹೆಸರು ಸ್ಪಷ್ಟವಾಗಿಲ್ಲ", "fields":fields,
              "notes":[english for english, _ in issues + advisories],
              "kannada_notes":[kn for _, kn in issues + advisories],
              "kannada_summary":", ".join(schedule) + "." if schedule else None,
              "english":None, "kannada":None, "source":" · ".join(v for k,v in values.items() if k!="number"),
              "check_text":None}
    if values.get("name") and (values.get("dose") or derived) and values.get("frequency") and not issues:
        name, form, strength = medicine_name(values["name"])
        parts = ["Take", f"[{name}]" if not is_listed(name) else name]
        if strength:
            parts.append(strength)
        if derived:
            parts.append(f"{derived[0]} {derived[1]}" + ("s" if derived[0] != 1 else ""))
        for field in fields:
            if field["label"] not in (LABELS["quantity"], "Dose per administration (calculated)"):
                parts.append(field["english"])
        instruction = " ".join(parts)
        rx = extract(instruction)
        if rx.drug_name and rx.dose_quantity and not rx.unresolved:
            english = simplify(rx)
            formal, everyday, _ = translate(rx,english)
            if check(rx,english,formal).passed and check(rx,english,everyday).passed:
                result.update(english=english, kannada=everyday, check_text=instruction)
    if not result["check_text"] and not issues:
        result["notes"].append("The complete wording needs pharmacist review.")
        result["kannada_notes"].append(NEEDS_REVIEW)
    return result


def scan_transcript(entry):
    """Read the scan as an excerpt when the row needs review."""
    if entry["check_text"] or not entry["kannada_notes"]:
        return None
    parts = ["ಔಷಧ ಚೀಟಿಯಿಂದ ಓದಿದ ಮಾಹಿತಿ.", *entry["kannada_notes"]]
    # Unknown wording may change the rest of the directions. In that case
    # read the review messages only. Dispensed quantities never enter this clip.
    unclear_directions = any(
        field["kannada"] is None and field["label"] != LABELS["quantity"]
        for field in entry["fields"]
    )
    if entry["kannada_summary"] and not unclear_directions:
        parts.append("ಚೀಟಿಯಲ್ಲಿ ಕಾಣುವ ಸಮಯ ಮತ್ತು ಅವಧಿ.")
        parts.append(entry["kannada_summary"])
    return " ".join(parts)


def read_table(boxes):
    """Use header-relative baselines to accommodate a slightly tilted scan."""
    anchors = [b for b in boxes if header(b["text"]) == "name"]
    entries = []
    found = False
    for index, anchor in enumerate(anchors):
        height = max(anchor["h"], .004)
        headers = {}
        for b in boxes:
            key = header(b["text"])
            if key and abs(b["y"]-anchor["y"]) < 1.7*height:
                headers[key] = b
        if not ({"frequency","instruction","duration","dose","quantity"} & headers.keys()):
            continue
        found = True
        columns = sorted(headers.items(), key=lambda pair:pair[1]["x"])
        stop = anchors[index+1]["y"]-height if index+1 < len(anchors) else 1.1
        body = []
        for b in boxes:
            if not anchor["y"]-height < b["y"] < stop:
                continue
            col = next(((k,h) for k,h in reversed(columns) if b["x"] >= h["x"]-.018),None)
            if not col:
                continue
            key, head = col
            offset = b["y"]-head["y"]
            if offset <= max(height,head["h"])*.85:
                continue
            if SECTION.match(b["text"]):
                stop = min(stop,b["y"]-height*.4)
            if key == "number" and re.fullmatch(r"(?:no\.?|[\W_]+)",b["text"],re.I):
                continue
            body.append((offset,key,b))
        groups = []
        for offset,key,b in sorted(body,key=lambda item:item[0]):
            if b["y"] >= stop:
                continue
            if not groups or offset - median(groups[-1][0]) > .85*max(height,b["h"]):
                groups.append(([],{}))
            offsets, row = groups[-1]
            offsets.append(offset)
            row.setdefault(key,[]).append(b)
        for _, row in groups:
            if not row.keys()-{"number"}:
                continue
            for parts in row.values():
                parts.sort(key=lambda b:b["x"])
            entries.append(table_row(row))
    return entries if found else None


def free_text_entries(text):
    entries, pending = [], []
    names = re.compile(r"\b(?:"+"|".join(re.escape(x) for x in sorted(drug_aliases(),key=len,reverse=True))+r")\b",re.I)
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if SECTION.match(line):
            if pending:
                entries.append(pending)
                pending = []
            continue
        numbered = re.match(r"^\d+[.)]\s+\w",line)
        strength = re.search(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|ml)\b",line,re.I)
        schedule = re.search(r"\b(?:bid|tds|qid|daily|twice|capsules?|tablets?)\b",line,re.I)
        continuation = pending and re.match(r"^(?:if|unless|except|then|do not|hold if|stop if|for\s+\d|after |before |with |at bedtime)",line,re.I)
        if not continuation and (START.match(line) or names.search(line) or strength or numbered or schedule):
            direction = re.match(r"^(?:take\b|\d+(?:\.\d+)?\s*(?:tablet|capsule|ml|drop|puff)|once\b|twice\b)", line, re.I)
            product_followed_by_sig = (
                len(pending) == 1 and direction and not names.search(line)
                and not re.search(
                    r"\b(?:take|daily|bid|bd|tds|tid|qid|od|qd|hs|sos|prn|1-[01]-1|tablets|capsules)\b",
                    pending[0], re.I)
            )
            if pending and not product_followed_by_sig:
                entries.append(pending)
                pending = []
            pending.append(line)
        elif pending:
            pending.append(line)
    if pending:
        entries.append(pending)
    result = []
    for lines in entries:
        original = " ".join(lines)
        source = re.sub(r"^(?:\d+[.)]\s+|[-•]\s*)","",original)
        rx = extract(source)
        english, kannada = None, None
        ambiguous_context = re.search(r"\b(?:history|allerg(?:y|ies)|discontinued|unless|hold all|do not take|previous medication)\b",text,re.I)
        if not rx.unresolved and not ambiguous_context:
            plain = simplify(rx)
            formal, everyday, _ = translate(rx,plain)
            if check(rx,plain,formal).passed and check(rx,plain,everyday).passed:
                english, kannada = plain, everyday
        result.append({"medicine":rx.drug_name or lines[0], "source":original, "fields":[],
                       "english":english, "kannada":kannada, "check_text":source if kannada else None,
                       "kannada_summary":None, "kannada_notes":[] if kannada else [NEEDS_REVIEW],
                       "notes":[] if kannada else ["The complete wording needs pharmacist review."]})
    return result

