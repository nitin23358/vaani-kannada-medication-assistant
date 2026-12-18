"""Score fixed synthetic suites with the hybrid checker. Labels are read only after checking.

Two suites exist:

* ``adversarial`` (default): ``data/h2_adversarial_benchmark.json``: 500 controls and
  1,000 corrupted candidates in five categories, built by ``tools/build_datasets.py``.
* ``template``: ``data/synthetic_benchmark.json``: the original 500 + 500 template suite
  built by ``tools/build_benchmark.py``.
"""
import hashlib
import json
import time
from collections import Counter
from functools import lru_cache
from pathlib import Path

from app.services.nlp_pipeline import extract, simplify
from app.services.safety_checker import CLINICAL, check

DATA = Path(__file__).resolve().parents[3] / "data"
FIXTURES = DATA / "synthetic_benchmark.json"
ADVERSARIAL = DATA / "h2_adversarial_benchmark.json"
FIELDS = {"wrong_dose":"dose_quantity","wrong_frequency":"frequency_per_day",
          "wrong_meal_timing":"timing_when","wrong_duration":"duration_days"}
# Which checker fields correctly explain each corruption type.
EXPECTED = {"wrong_dose": {"dose_quantity"}, "wrong_frequency": {"frequency_per_day"},
            "wrong_meal_timing": {"timing_when"}, "wrong_duration": {"duration_days"},
            "negated_instruction": {"action", "coverage"}}
INDICTRANS2 = DATA / "h2_indictrans2_benchmark.json"
SUITES = ("adversarial", "indictrans2", "template")
ERROR_NAMES = {"wrong_action": "negated_instruction"}


def _rates(m: dict) -> dict:
    tp, fp, tn, fn = (m[k] for k in ("tp", "fp", "tn", "fn"))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return {"precision": precision, "recall": recall,
            "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
            "false_alarm_rate": fp / (fp + tn) if fp + tn else 0.0}


@lru_cache(maxsize=2048)
def _source(text: str):
    rx = extract(text)
    return rx, simplify(rx)


def run_benchmark(suite: str = "adversarial") -> dict:
    if suite not in SUITES:
        raise ValueError(f"Unknown suite {suite!r}; expected one of {SUITES}")
    if suite == "template":
        return _run_template()
    if suite == "indictrans2":
        if not INDICTRANS2.is_file():
            raise FileNotFoundError("Run backend/tools/build_indictrans2_benchmark.py first")
        return _run_adversarial(INDICTRANS2, "indictrans2")
    return _run_adversarial()


def _indictrans2_cases(body: dict) -> dict:
    """Map the IndicTrans2 suite onto the adversarial case format."""
    cases = [{"id": c["id"], "source": c["source"], "candidate": c["candidate"], "pair_id": c["id"],
              "expected_block": False, "register": "everyday (IndicTrans2)"} for c in body["controls"]]
    cases += [{"id": a["id"], "source": a["source"], "candidate": a["candidate"],
               "pair_id": a["id"].split("-")[0], "expected_block": True, "register": "everyday (IndicTrans2)",
               "error": ERROR_NAMES.get(a["error_type"], a["error_type"])} for a in body["altered"]]
    order = ["wrong_dose", "wrong_frequency", "wrong_meal_timing", "wrong_duration", "negated_instruction"]
    return {**body, "cases": cases, "categories": [c for c in order if any(x.get("error") == c for x in cases)]}


def _run_adversarial(path: Path = ADVERSARIAL, suite: str = "adversarial") -> dict:
    started = time.perf_counter()
    raw = path.read_bytes()
    body = json.loads(raw)
    if suite == "indictrans2":
        body = _indictrans2_cases(body)
    rows = body["cases"]
    hybrid = dict(tp=0, fp=0, tn=0, fn=0)
    rules = dict(tp=0, fp=0, tn=0, fn=0)
    semantic = dict(tp=0, fp=0, tn=0, fn=0)
    totals, caught, attributed, by_rules, by_semantic = Counter(), Counter(), Counter(), Counter(), Counter()
    missed, false_alarms, examples = [], [], {}
    pairs = set()
    for row in rows:
        rx, simple = _source(row["source"])
        result = check(rx, simple, row["candidate"])
        pairs.add(row["pair_id"])
        blocked = not result.passed
        rule_hit = any(m["stage"] == "kannada" and m["field"] in CLINICAL for m in result.mismatches)
        semantic_hit = any(m["stage"] == "back_translation" for m in result.mismatches)
        if row["expected_block"]:
            error = row["error"]
            totals[error] += 1
            caught[error] += int(blocked)
            attributed[error] += int(any(m["field"] in EXPECTED[error] for m in result.mismatches))
            by_rules[error] += int(rule_hit)
            by_semantic[error] += int(semantic_hit)
            hybrid["tp" if blocked else "fn"] += 1
            rules["tp" if rule_hit else "fn"] += 1
            semantic["tp" if semantic_hit else "fn"] += 1
            if not blocked:
                missed.append(row["id"])
            elif error not in examples:
                examples[error] = {"id": row["id"], "source": row["source"], "candidate": row["candidate"],
                                   "register": row["register"],
                                   "detected": [m["message"] for m in result.mismatches][:3]}
        else:
            hybrid["fp" if blocked else "tn"] += 1
            rules["fp" if rule_hit else "tn"] += 1
            semantic["fp" if semantic_hit else "tn"] += 1
            if blocked:
                false_alarms.append(row["id"])
    rates = _rates(hybrid)
    extra = ({"coverage": body["coverage"], "model": body.get("model")} if suite == "indictrans2" else {})
    return {"suite": suite, **extra, "total": len(rows), "controls": hybrid["tn"] + hybrid["fp"],
            "altered": hybrid["tp"] + hybrid["fn"], "source_families": len(pairs),
            "catch_rate": rates["recall"], **rates, "confusion": hybrid,
            "rules_only_confusion": rules, "semantic_only_confusion": semantic,
            "rules_only": _rates(rules), "semantic_only": _rates(semantic),
            "unsafe_passes": hybrid["fn"], "correct_controls_blocked": hybrid["fp"],
            "missed_case_ids": missed, "blocked_control_ids": false_alarms,
            "by_error": [{"error": e, "total": totals[e], "caught": caught[e], "attributed": attributed[e],
                          "rules_caught": by_rules[e], "semantic_caught": by_semantic[e]}
                         for e in body["categories"]],
            "examples": examples, "target": 0.95, "target_met": rates["recall"] >= 0.95,
            "fixture_sha256": hashlib.sha256(raw).hexdigest(),
            "elapsed_ms": round((time.perf_counter() - started) * 1000),
            "provenance": body["provenance"]}


def _run_template() -> dict:
    raw = FIXTURES.read_bytes()
    rows = json.loads(raw)
    matrix = dict(tp=0,fp=0,tn=0,fn=0)
    rules = dict(tp=0,fp=0,tn=0,fn=0)
    totals = Counter()
    targeted = Counter()
    false_alarms = []
    missed = []
    unsafe_passes = 0
    correct_denials = 0
    families = set()
    for row in rows:
        rx, simple = _source(row["source"])
        result = check(rx, simple, row["candidate"])
        families.add(row["source_id"])
        changed = row["expected_block"]
        specific = any(m["field"] == FIELDS.get(row["error"]) and m["stage"] in {"kannada","back_translation"}
                       for m in result.mismatches)
        blocked = not result.passed
        if changed:
            totals[row["error"]] += 1
            targeted[row["error"]] += int(specific)
            matrix["tp" if specific else "fn"] += 1
            rules["tp" if specific and result.rule_score < 1 else "fn"] += 1
            unsafe_passes += int(not blocked)
            if not specific:
                missed.append(row["id"])
        else:
            specific_alert = blocked and result.risk_level == "high"
            matrix["fp" if specific_alert else "tn"] += 1
            rules["fp" if result.rule_score < 1 else "tn"] += 1
            correct_denials += int(blocked)
            if blocked:
                false_alarms.append(row["id"])
    rates = _rates(matrix)
    return {"suite": "template", "total":len(rows),"controls":matrix["tn"]+matrix["fp"],
            "altered":matrix["tp"]+matrix["fn"],"source_families":len(families),
            "catch_rate": rates["recall"], **rates, "confusion":matrix,
            "rules_only_confusion":rules,"unsafe_passes":unsafe_passes,"correct_controls_blocked":correct_denials,
            "missed_case_ids":missed,"blocked_control_ids":false_alarms,
            "by_error":[{"error":e,"total":totals[e],"caught":targeted[e],"attributed":targeted[e]} for e in FIELDS],
            "target":0.95,"target_met":rates["recall"] >= 0.95,"fixture_sha256":hashlib.sha256(raw).hexdigest(),
            "provenance":"Unreviewed synthetic template stress test. Scores describe this suite only."}
