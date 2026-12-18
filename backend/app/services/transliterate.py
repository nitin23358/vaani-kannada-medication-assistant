"""Deterministic English -> Kannada-script transliteration for unlisted medicine names.

Used only for brand names read from a prescription that are not in the glossary
(e.g. "Sinarest", "Cipmox", "LCZ"). It affects pronunciation, never dosing: the
Kannada text always carries the original Latin name in brackets, and the safety
checker re-derives this transliteration to confirm the name was not altered.
"""
import re

LETTERS = {  # spoken letter names for acronyms such as "LCZ"
    "a": "ಎ", "b": "ಬಿ", "c": "ಸಿ", "d": "ಡಿ", "e": "ಇ", "f": "ಎಫ್", "g": "ಜಿ", "h": "ಎಚ್",
    "i": "ಐ", "j": "ಜೆ", "k": "ಕೆ", "l": "ಎಲ್", "m": "ಎಂ", "n": "ಎನ್", "o": "ಒ", "p": "ಪಿ",
    "q": "ಕ್ಯೂ", "r": "ಆರ್", "s": "ಎಸ್", "t": "ಟಿ", "u": "ಯು", "v": "ವಿ", "w": "ಡಬ್ಲ್ಯೂ",
    "x": "ಎಕ್ಸ್", "y": "ವೈ", "z": "ಜೆಡ್",
}
# Longest match first. Consonant values are bare consonants (implicit 'a' removed by virama).
CONSONANTS = {
    "sh": "ಶ", "ch": "ಚ", "th": "ತ", "ph": "ಫ", "kh": "ಖ", "gh": "ಘ", "ck": "ಕ", "qu": "ಕ್ವ",
    "b": "ಬ", "c": "ಕ", "d": "ಡ", "f": "ಫ", "g": "ಗ", "h": "ಹ", "j": "ಜ", "k": "ಕ", "l": "ಲ",
    "m": "ಮ", "n": "ನ", "p": "ಪ", "q": "ಕ", "r": "ರ", "s": "ಸ", "t": "ಟ", "v": "ವ", "w": "ವ",
    "x": "ಕ್ಸ", "y": "ಯ", "z": "ಜ",
}
VOWELS = {  # (independent, dependent sign)
    "aa": ("ಆ", "ಾ"), "ee": ("ಈ", "ೀ"), "oo": ("ಊ", "ೂ"), "ai": ("ಐ", "ೈ"), "au": ("ಔ", "ೌ"),
    "ou": ("ಔ", "ೌ"), "a": ("ಅ", ""), "e": ("ಎ", "ೆ"), "i": ("ಇ", "ಿ"), "o": ("ಒ", "ೊ"),
    "u": ("ಉ", "ು"), "y": ("ಇ", "ಿ"),
}
VIRAMA = "್"


def _word(word: str) -> str:
    w = word.lower()
    if len(w) <= 4 and (word.isupper() or not re.search(r"[aeiou]", w)):
        return " ".join(LETTERS[ch] for ch in w if ch in LETTERS)  # acronym: spell it
    out, i, pending = [], 0, None  # pending = consonant awaiting a vowel sign
    while i < len(w):
        if not w[i].isalpha():
            if pending:
                out.append(pending + VIRAMA)
                pending = None
            out.append(w[i])
            i += 1
            continue
        vowel = next((v for v in VOWELS if w.startswith(v, i) and not (v == "y" and pending is None)), None)
        if vowel and (vowel != "y" or pending):
            independent, sign = VOWELS[vowel]
            out.append(pending + sign if pending else independent)
            pending = None
            i += len(vowel)
            continue
        cons = next(c for c in sorted(CONSONANTS, key=len, reverse=True) if w.startswith(c, i)) \
            if any(w.startswith(c, i) for c in CONSONANTS) else None
        if cons is None:
            i += 1
            continue
        value = CONSONANTS[cons]
        if cons == "c" and w[i + 1:i + 2] in ("e", "i", "y"):
            value = "ಸ"  # soft c: "cipmox" -> ಸಿ...
        if pending:
            out.append(pending + VIRAMA)
        pending = value
        i += len(cons)
    if pending:
        out.append(pending + VIRAMA)
    return "".join(out)


def to_kannada(name: str) -> str:
    """Transliterate a Latin medicine name; digits and spaces are kept."""
    return " ".join(_word(part) for part in name.split() if part)


def spoken_name(name: str) -> str:
    """Kannada text for an unlisted name: transliteration + original in brackets."""
    return f"{to_kannada(name)} ({name})"
