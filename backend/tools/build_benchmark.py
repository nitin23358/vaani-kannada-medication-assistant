"""Build reproducible synthetic QA pairs independently of the parser and translator.

These are authored templates. Labels describe the constructed perturbation, not a
reviewer's assessment. No candidate here is authorized for patient playback.
"""
import itertools
import json
import random
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[2] / "data" / "synthetic_benchmark.json"
NUMBERS = {1: "ಒಂದು", 2: "ಎರಡು", 3: "ಮೂರು", 4: "ನಾಲ್ಕು"}
TYPES = ("wrong_dose", "wrong_frequency", "wrong_meal_timing", "wrong_duration")


def build_cases() -> list[dict]:
    combinations = list(itertools.product(range(1, 5), range(1, 5), ("before", "after"), range(1, 22)))
    rng = random.Random(2305)
    rng.shuffle(combinations)
    rows = []
    for index, (qty, freq, meal, days) in enumerate(combinations[:500]):
        noun = "tablet" if qty == 1 else "tablets"
        frequency = {1: "once", 2: "twice", 3: "three times", 4: "four times"}[freq]
        source = f"Take {qty} {noun} {frequency} daily {meal} food for {days} " + ("day" if days == 1 else "days")
        error = TYPES[index % len(TYPES)]
        for bad in (False, True):
            q, f, m, d = qty, freq, meal, days
            if bad:
                if error == "wrong_dose":
                    q = 1 + qty % 4
                elif error == "wrong_frequency":
                    f = 1 + freq % 4
                elif error == "wrong_meal_timing":
                    m = "before" if meal == "after" else "after"
                else:
                    d += 1
            meal_kn = "ಊಟದ ನಂತರ" if m == "after" else "ಊಟಕ್ಕೆ ಮೊದಲು"
            pieces = [f"{q} ಮಾತ್ರೆ", f"ದಿನಕ್ಕೆ {NUMBERS[f]} ಬಾರಿ", meal_kn, f"{d} ದಿನಗಳವರೆಗೆ"]
            # Word order and digit/number-word choices vary across families.
            if index % 2:
                pieces = [pieces[3], pieces[2], pieces[1], pieces[0]]
            candidate = ", ".join(pieces) + ", ತೆಗೆದುಕೊಳ್ಳಿ."
            rows.append({"id": f"B{index:03}-{'altered' if bad else 'control'}",
                         "source_id": f"B{index:03}", "source": source, "candidate": candidate,
                         "error": error if bad else None, "expected_block": bad})
    rng.shuffle(rows)
    return rows


if __name__ == "__main__":
    cases = build_cases()
    OUTPUT.write_text(json.dumps(cases, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {len(cases)} synthetic fixtures to {OUTPUT.name}")
