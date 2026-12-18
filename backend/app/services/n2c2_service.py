"""Read the supplied synthetic corpus. Offsets index Unicode after universal newlines."""
import re
import zipfile
from pathlib import Path, PurePosixPath
from typing import Literal

PROJECT = Path(__file__).resolve().parents[3]
DATA_ROOT = PROJECT / "data" / "n2c2_2018_track2_demo_505"
ARCHIVE = PROJECT / "n2c2_2018_track2_505.zip"
FIELD_LABELS = ("Drug", "Strength", "Form", "Dosage", "Frequency", "Route", "Duration")
PROVENANCE = "Synthetic English n2c2-style development corpus (505 notes)."
LABELS = {"Drug", "Form", "Strength", "Dosage", "Route", "Frequency", "Duration", "ADE", "Reason"}


def parse_annotations(text: str, annotations: str) -> tuple[list[dict], list[dict]]:
    entities = {}
    relations = []
    ids = set()
    for line_number, line in enumerate(annotations.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            key, meta, *rest = line.split("\t", 2)
            if key in ids:
                raise ValueError(f"duplicate ID {key}")
            ids.add(key)
            if re.fullmatch(r"T\d+", key):
                label, offsets = meta.split(" ", 1)
                if label not in LABELS or len(rest) != 1:
                    raise ValueError("unknown entity or missing surface")
                spans = []
                for segment in offsets.split(";"):
                    start, end = map(int, segment.split())
                    if not (0 <= start < end <= len(text)) or (spans and start < spans[-1][1]):
                        raise ValueError(f"invalid interval {segment}")
                    spans.append([start, end])
                if " ".join(text[a:b] for a,b in spans) != rest[0]:
                    raise ValueError(f"surface mismatch {key}")
                entities[key] = dict(id=key, label=label, text=rest[0], spans=spans,
                                     start=spans[0][0], end=spans[-1][1])
            elif re.fullmatch(r"R\d+", key):
                label, a, b = meta.split()
                roles = dict(x.split(":", 1) for x in (a,b))
                if set(roles) != {"Arg1", "Arg2"} or rest:
                    raise ValueError("invalid relation roles")
                relations.append(dict(id=key, label=label, arg1=roles["Arg1"], arg2=roles["Arg2"]))
            else:
                raise ValueError(f"unsupported annotation {key}")
        except (ValueError, IndexError) as exc:
            raise ValueError(f"Annotation line {line_number}: {exc}") from exc
    for edge in relations:
        attribute = entities.get(edge["arg1"])
        drug = entities.get(edge["arg2"])
        if not attribute or not drug or drug["label"] != "Drug" or attribute["label"] == "Drug":
            raise ValueError(f"Invalid attribute/drug endpoints in {edge['id']}")
        if edge["label"] != attribute["label"] + "-Drug":
            raise ValueError(f"Invalid relation type in {edge['id']}")
    return list(entities.values()), relations


def discharge_instructions(text: str) -> list[str]:
    section = text.partition("Discharge Medications:\n")[2].split("\n\n", 1)[0]
    orders = []
    for line in section.splitlines():
        start = re.match(r"^\d+\.\s+(.+)$", line)
        if start:
            orders.append(start.group(1))
        elif orders and line.strip() and not re.fullmatch(
            r"Disp:\*[^*\n]*\*\s+Refills:\*[^*\n]*\*\s*", line
        ):
            # Retain wrapped clinical qualifiers. Uncertainty can then block the whole SIG.
            orders[-1] += "\n" + line
    return orders


def ensure_corpus(archive: Path = ARCHIVE, root: Path = DATA_ROOT) -> bool:
    """Extract the .txt/.ann notes from the project zip when the data folder is absent."""
    if (root / "test").is_dir() and (root / "train").is_dir():
        return False
    if not archive.is_file():
        raise FileNotFoundError(f"Neither {root} nor {archive} is available")
    prefix = root.name + "/"
    with zipfile.ZipFile(archive) as bundle:
        for member in bundle.infolist():
            name = PurePosixPath(member.filename)
            if (member.is_dir() or not member.filename.startswith(prefix) or ".." in name.parts
                    or name.suffix not in {".txt", ".ann", ".md"} or len(name.parts) > 3):
                continue
            target = root.parent.joinpath(*name.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(bundle.read(member))
    return True


def _numbers(text: str) -> list[float]:
    words = dict(zip("one two three four five six seven eight nine ten".split(), range(1, 11)))
    found = re.findall(r"\d+(?:\.\d+)?|\b(?:" + "|".join(words) + r")\b", text.casefold())
    return [float(words.get(x, x)) for x in found]


def _ours(rx) -> dict:
    dose = None
    if rx.dose_quantity is not None:
        dose = f"{rx.dose_quantity:g} {rx.dose_unit or 'per dose'}"
    frequency = None
    if rx.frequency_per_day:
        frequency = f"{rx.frequency_per_day}/day" + (f" ({', '.join(rx.dayparts)})" if rx.dayparts else "")
    return {"Drug": rx.drug_name, "Strength": rx.strength, "Form": rx.form, "Dosage": dose,
            "Frequency": frequency, "Route": rx.route,
            "Duration": f"{rx.duration_days} days" if rx.duration_days else None}


def _agree(label: str, ours, gold: list[str], rx) -> str:
    from app.services.nlp_pipeline import extract

    if not gold:
        return "extra" if ours else "absent"
    if not ours:
        return "missed"
    joined = " ".join(gold).casefold()
    if label == "Drug":
        from app.services.nlp_pipeline import drug_aliases
        ok = (ours.casefold() in joined or any(g.casefold() in ours.casefold() for g in gold)
              or any(drug_aliases().get(g.casefold()) == ours for g in gold))
    elif label in {"Strength", "Dosage"}:
        value = rx.dose_quantity if label == "Dosage" else float(ours.split()[0])
        ok = value in _numbers(joined)
    elif label == "Form":
        ok = ours[:3].casefold() in joined
    elif label == "Frequency":
        ok = any(extract("take " + g).frequency_per_day == rx.frequency_per_day for g in gold)
    elif label == "Route":
        ok = any(extract("take 1 tablet daily " + g).route == rx.route for g in gold)
    else:
        ok = rx.duration_days in _numbers(joined)
    return "match" if ok else "mismatch"


def line_comparisons(note: dict) -> list[dict]:
    """Run the instruction extractor on each discharge line and set it beside the .ann labels."""
    from app.services.nlp_pipeline import extract

    text = note["text"]
    rows = []
    cursor = 0
    for line in note["medication_lines"]:
        start = text.find(line, cursor)
        if start < 0:
            continue
        cursor = end = start + len(line)
        gold = {label: [] for label in FIELD_LABELS}
        for entity in note["entities"]:
            if entity["label"] in gold and start <= entity["start"] and entity["end"] <= end:
                gold[entity["label"]].append(entity["text"])
        rx = extract(line)
        ours = _ours(rx)
        fields = [{"label": label, "gold": gold[label], "extracted": ours[label],
                   "status": _agree(label, ours[label], gold[label], rx)} for label in FIELD_LABELS]
        rows.append({"line": line, "start": start, "end": end, "fields": fields,
                     "unresolved": rx.unresolved, "assistant_ready": not rx.unresolved})
    return rows


def list_samples(split: Literal["test","train"] = "test", offset: int = 0, limit: int = 5) -> dict:
    if split not in {"train", "test"} or offset < 0 or not 1 <= limit <= 50:
        raise ValueError("Expected train/test, nonnegative offset and limit between 1 and 50")
    directory = DATA_ROOT / split
    if not directory.is_dir():
        ensure_corpus()
    if not directory.is_dir():
        raise FileNotFoundError(f"Synthetic corpus missing from {directory}")
    files = sorted(directory.glob("*.txt"))
    items = []
    for path in files[offset:offset+limit]:
        text = path.read_text(encoding="utf-8")
        entities, relations = parse_annotations(text, path.with_suffix(".ann").read_text(encoding="utf-8"))
        lines = discharge_instructions(text)
        item = dict(id=path.stem, split=split, text=text, entities=entities,
                    relations=relations, medication_lines=lines)
        item["line_comparisons"] = line_comparisons(item)
        items.append(item)
    return dict(total=len(files), items=items, provenance=PROVENANCE)
