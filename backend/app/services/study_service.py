"""Pilot-study instruments for hypotheses H1, H3 and H4 (H2 is the benchmark).

H1  Comprehension: Kannada audio vs written English (between-subjects, randomized arm).
H3  Schedule set-up: can the participant place the doses on a day grid correctly?
H4  AMR awareness: antibiotic-use knowledge before vs after the AMR message (within-subjects).

The stimuli are fixed prescriptions that pass the full safety pipeline. Answer keys are derived
from the FHIR extraction and never leave the server. Studies with people need ethics approval
first; facilitator dry runs are flagged "practice" and excluded from every statistic.
"""
import math
import random
from functools import lru_cache

from app.services.nlp_pipeline import extract, simplify
from app.services.safety_checker import check
from app.services.translator import translate

SCENARIOS = {
    "s1": "Take Amoxicillin 500 mg 1-0-1 after food for 5 days",
    "s2": "Paracetamol 650 mg 1 tablet TDS after food x 3 days",
    "s3": "Cetirizine 10 mg 1 tablet HS x 7 days",
    "s4": "Azithromycin 500 mg 1 tablet OD before food x 3 days",
}
SLOTS = ("morning", "afternoon", "evening", "night")
OPTIONS = {
    "dose": ["1", "2", "3"],
    "frequency": ["1", "2", "3", "4"],
    "food": ["before", "after", "none"],
    "days": ["3", "5", "7", "10"],
}
# Knowledge items tied to the AMR message. Kannada wording is a research draft for review.
AMR_ITEMS = [
    {"id": "q1", "english": "You can stop an antibiotic as soon as you feel better.",
     "kannada": "ಆರಾಮವಾದ ತಕ್ಷಣ ಆಂಟಿಬಯಾಟಿಕ್ ನಿಲ್ಲಿಸಬಹುದು.", "answer": False},
    {"id": "q2", "english": "Leftover antibiotic tablets can be given to family members.",
     "kannada": "ಉಳಿದ ಆಂಟಿಬಯಾಟಿಕ್ ಮಾತ್ರೆಗಳನ್ನು ಮನೆಯವರಿಗೆ ಕೊಡಬಹುದು.", "answer": False},
    {"id": "q3", "english": "You should finish the full course for as many days as the doctor said.",
     "kannada": "ವೈದ್ಯರು ಹೇಳಿದಷ್ಟು ದಿನ ಪೂರ್ತಿ ಕೋರ್ಸ್ ಮುಗಿಸಬೇಕು.", "answer": True},
]
ARMS = ("english_text", "kannada_audio")
MIN_PER_ARM = 10


@lru_cache(maxsize=None)
def scenario(sid: str) -> dict:
    """Run the real pipeline once; a stimulus that fails the safety gate is never used."""
    rx = extract(SCENARIOS[sid])
    simplified = simplify(rx)
    formal, everyday, method = translate(rx, simplified)
    safety = check(rx, simplified, everyday)
    if not safety.passed:
        raise ValueError(f"Study stimulus {sid} did not pass the safety gate")
    food = "before" if "AC" in rx.timing_when else "after" if "PC" in rx.timing_when else "none"
    slots = sorted({p.lower() for p in rx.dayparts} | ({"night"} if "HS" in rx.timing_when else set()))
    # "HS" alone means once a day at bedtime.
    frequency = rx.frequency_per_day or len(slots)
    if not frequency or not rx.duration_days:
        raise ValueError(f"Study stimulus {sid} lacks a scorable schedule")
    from app.services.amr_engine import aware_entry
    return {
        "id": sid, "english": rx.raw_text, "kannada": everyday, "safety": safety,
        "antibiotic": aware_entry(rx.drug_name or "", rx.route) is not None,
        "key": {"dose": f"{rx.dose_quantity:g}" if rx.dose_quantity else "1",
                "frequency": str(frequency), "food": food, "days": str(rx.duration_days)},
        "frequency": frequency, "required_slots": slots,
    }


def new_session_plan(rng: random.Random | None = None) -> dict:
    rng = rng or random.SystemRandom()
    order = list(SCENARIOS)
    rng.shuffle(order)
    return {"arm": rng.choice(ARMS), "order": order}


def public_scenario(sid: str, arm: str, session_id: str) -> dict:
    item = scenario(sid)
    stimulus = ({"kind": "text", "english": item["english"]} if arm == "english_text" else
                {"kind": "audio", "audio_url": f"/api/study/audio/{session_id}/{sid}"})
    return {"id": sid, "stimulus": stimulus, "options": OPTIONS}


def score_comprehension(sid: str, answers: dict, schedule: list[str]) -> dict:
    item = scenario(sid)
    fields = {k: str(answers.get(k, "")) == v for k, v in item["key"].items()}
    picked = {s for s in schedule if s in SLOTS}
    schedule_ok = len(picked) == item["frequency"] and set(item["required_slots"]) <= picked
    return {"fields": fields, "correct": sum(fields.values()), "total": len(fields),
            "all_correct": all(fields.values()), "schedule_correct": schedule_ok}


def score_amr(answers: dict) -> dict:
    marks = {q["id"]: answers.get(q["id"]) is q["answer"] for q in AMR_ITEMS}
    return {"items": marks, "correct": sum(marks.values()), "total": len(marks)}


def _phi(z: float) -> float:
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def two_proportion(x1: int, n1: int, x2: int, n2: int) -> dict:
    """Two-sided two-proportion z-test (treatment = 1, control = 2)."""
    if not n1 or not n2:
        return {"p1": None, "p2": None, "diff": None, "z": None, "p_value": None}
    p1, p2 = x1 / n1, x2 / n2
    pooled = (x1 + x2) / (n1 + n2)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    z = (p1 - p2) / se if se else 0.0
    return {"p1": p1, "p2": p2, "diff": p1 - p2, "z": z, "p_value": 2 * (1 - _phi(abs(z)))}


def mcnemar_exact(improved: int, worsened: int) -> float | None:
    """Exact two-sided McNemar (binomial on discordant pairs)."""
    n = improved + worsened
    if not n:
        return None
    k = min(improved, worsened)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def summarize(sessions: list[dict], responses: list[dict]) -> dict:
    real = {s["id"]: s for s in sessions if not s["practice"]}
    arm_of = {sid: s["arm"] for sid, s in real.items()}
    comp = {arm: {"participants": set(), "scenarios": 0, "all_correct": 0, "fields": 0, "fields_total": 0,
                  "schedules_ok": 0} for arm in ARMS}
    pre, post = {}, {}
    for r in responses:
        arm = arm_of.get(r["session"])
        if arm is None:
            continue
        if r["kind"] == "comprehension":
            bucket = comp[arm]
            bucket["participants"].add(r["session"])
            bucket["scenarios"] += 1
            bucket["all_correct"] += r["score"]["all_correct"]
            bucket["fields"] += r["score"]["correct"]
            bucket["fields_total"] += r["score"]["total"]
            bucket["schedules_ok"] += r["score"]["schedule_correct"]
        elif r["kind"] in {"amr_pre", "amr_post"}:
            (pre if r["kind"] == "amr_pre" else post)[r["session"]] = r["score"]["items"]
    arms = {arm: {"participants": len(b["participants"]), "scenarios": b["scenarios"],
                  "comprehension_rate": b["all_correct"] / b["scenarios"] if b["scenarios"] else None,
                  "field_accuracy": b["fields"] / b["fields_total"] if b["fields_total"] else None,
                  "schedule_rate": b["schedules_ok"] / b["scenarios"] if b["scenarios"] else None}
            for arm, b in comp.items()}
    a, e = comp["kannada_audio"], comp["english_text"]
    enough = min(arms["kannada_audio"]["participants"], arms["english_text"]["participants"]) >= MIN_PER_ARM
    h1 = two_proportion(a["all_correct"], a["scenarios"], e["all_correct"], e["scenarios"])
    h3 = two_proportion(a["schedules_ok"], a["scenarios"], e["schedules_ok"], e["scenarios"])
    paired = [sid for sid in pre if sid in post]
    improved = worsened = pre_total = post_total = 0
    for sid in paired:
        for q in pre[sid]:
            before, after = pre[sid][q], post[sid].get(q, False)
            improved += (not before) and after
            worsened += before and not after
            pre_total += before
            post_total += after
    items = len(paired) * len(AMR_ITEMS)
    return {
        "min_per_arm": MIN_PER_ARM, "arms": arms, "enough_data": enough,
        "excluded_practice": sum(1 for s in sessions if s["practice"]),
        "h1": {**h1, "label": "Fully correct comprehension: Kannada audio vs English text"},
        "h3": {**h3, "label": "Correct schedule set-up: Kannada audio vs English text"},
        "h4": {"participants": len(paired), "pre_rate": pre_total / items if items else None,
               "post_rate": post_total / items if items else None, "improved": improved,
               "worsened": worsened, "p_value": mcnemar_exact(improved, worsened),
               "enough_data": len(paired) >= MIN_PER_ARM,
               "label": "AMR knowledge before vs after the AMR message (exact McNemar)"},
        "caveat": ("Item-level tests treat each scenario as independent although each participant answers "
                   "several; report participant-level results alongside. Pilot data only."),
    }
