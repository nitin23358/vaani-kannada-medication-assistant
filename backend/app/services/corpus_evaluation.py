"""English NER baseline: learn surfaces on train, predict using note text alone."""
import re
from collections import Counter, defaultdict
from functools import lru_cache

from app.services.n2c2_service import DATA_ROOT, PROVENANCE, list_samples, parse_annotations


@lru_cache(maxsize=1)
def _vocabulary():
    counts = defaultdict(Counter)
    for annotation in sorted((DATA_ROOT / "train").glob("*.ann")):
        note = annotation.with_suffix(".txt").read_text(encoding="utf-8")
        entities, _ = parse_annotations(note, annotation.read_text(encoding="utf-8"))
        for entity in entities:
            counts[entity["text"].casefold()][entity["label"]] += 1
    if not counts:
        raise ValueError("Missing training corpus")
    labels = {surface: votes.most_common(1)[0][0] for surface, votes in counts.items()}
    longest_first = sorted(labels, key=lambda x: (-len(x), x))
    regexp = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, longest_first)) + r")(?!\w)", re.IGNORECASE)
    return labels, regexp


def predict_entities(text: str) -> list[dict]:
    labels, regexp = _vocabulary()
    return [{"label": labels[m.group().casefold()], "start": m.start(), "end": m.end(),
             "text": m.group()} for m in regexp.finditer(text) if m.group().casefold() in labels]


def _keys(entities: list[dict]) -> set[tuple]:
    return {(e["label"], e["start"], e["end"]) for e in entities}


def compare_note(note: dict) -> dict:
    predicted = predict_entities(note["text"])
    pred, gold = _keys(predicted), _keys(note["entities"])
    return {**note, "predicted_entities": predicted,
            "extraction_counts": {"tp": len(pred & gold), "fp": len(pred - gold), "fn": len(gold - pred)}}


@lru_cache(maxsize=1)
def extraction_metrics() -> dict:
    counts = defaultdict(Counter)
    notes = 0
    for offset in range(0, len(list((DATA_ROOT / "test").glob("*.txt"))), 25):
        for item in list_samples("test", offset, 25)["items"]:
            pred = _keys(predict_entities(item["text"]))
            gold = _keys(item["entities"])
            for outcome, keys in (("tp", gold & pred), ("fp", pred - gold), ("fn", gold - pred)):
                counts["overall"][outcome] += len(keys)
                for label, _, _ in keys:
                    counts[label][outcome] += 1
            notes += 1

    def metrics(c: Counter) -> dict:
        tp, fp, fn = (c[k] for k in ("tp", "fp", "fn"))
        return {"tp":tp, "fp":fp, "fn":fn, "precision":tp/max(1,tp+fp), "recall":tp/max(1,tp+fn),
                "f1":2*tp/max(1,2*tp+fp+fn)}

    return {"method":"Train-surface longest-match NER; exact span and type",
            "notes":notes,"provenance":PROVENANCE,"overall":metrics(counts.pop("overall")),
            "by_label":{name:metrics(c) for name,c in sorted(counts.items())}}
