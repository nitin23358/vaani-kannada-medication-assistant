"""Kannada renderers for the controlled prescription grammar."""
import logging
import os
from functools import lru_cache
from pathlib import Path
from threading import Lock

from app.schemas import ExtractedPrescription
from app.services.nlp_pipeline import format_number, glossary

log = logging.getLogger(__name__)
_MODEL_LOCK = Lock()
COUNT = {1:"ಒಂದು", 2:"ಎರಡು", 3:"ಮೂರು", 4:"ನಾಲ್ಕು"}
UNIT = {"mcg":"microgram", "mg":"milligram", "g":"gram", "mL":"millilitre",
        "tablet":"tablet", "capsule":"capsule", "drop":"drop", "puff":"puff"}
ROUTE = {"oral":"orally", "topical":"topical", "intravenous":"intravenous",
         "subcutaneous":"subcutaneous", "inhalation":"inhalation"}
MEAL = {"AC":"before food", "PC":"after food", "HS":"at bedtime", "C":"with food"}


def _kn(term: str) -> str:
    return glossary()[term.casefold()]["kannada"]


def drug_kannada(name: str) -> str:
    """Glossary Kannada for listed medicines; transliteration + original for brand names."""
    from app.services.nlp_pipeline import is_listed
    from app.services.transliterate import spoken_name
    return _kn(name) if is_listed(name) else spoken_name(name)


def _template(rx: ExtractedPrescription, formal: bool) -> str:
    chunks = []
    if rx.drug_name:
        chunks.append(drug_kannada(rx.drug_name))
    if rx.strength:
        value, unit = rx.strength.split()
        chunks.append("ಔಷಧದ ಸಾಮರ್ಥ್ಯ " + value + " " + _kn(UNIT[unit]))
    if rx.form and rx.form != rx.dose_unit:
        chunks.append(_kn(rx.form))
    if rx.dose_quantity is not None:
        amount = format_number(rx.dose_quantity)
        if rx.dose_unit:
            chunks.append(amount + " " + _kn(UNIT[rx.dose_unit]))
        else:
            chunks.append("ಪ್ರತಿ ಬಾರಿ " + amount)
    if rx.frequency_per_day:
        count = COUNT.get(rx.frequency_per_day, str(rx.frequency_per_day))
        chunks.append(("ಪ್ರತಿದಿನ " if formal else "ದಿನಕ್ಕೆ ") + count + " ಬಾರಿ")
    if rx.dayparts:
        chunks.append(" ಮತ್ತು ".join(_kn(part) for part in rx.dayparts))
    for code in rx.timing_when:
        timing = _kn(MEAL[code])
        if formal:
            timing = {"AC":"ಆಹಾರ ಸೇವಿಸುವ ಮೊದಲು", "PC":"ಆಹಾರ ಸೇವಿಸಿದ ನಂತರ",
                      "C":"ಆಹಾರದೊಂದಿಗೆ"}.get(code, timing)
        chunks.append(timing)
    if rx.duration_days:
        chunks.append(str(rx.duration_days) + (" ದಿನಗಳ ಕಾಲ" if formal else " ದಿನಗಳವರೆಗೆ"))
    if rx.route:
        chunks.append(_kn(ROUTE[rx.route]))
    if rx.as_needed:
        chunks.append("ಅವಶ್ಯಕತೆ ಇದ್ದಾಗ" if formal else _kn("as needed"))
    if rx.stat:
        chunks.append(_kn("immediately"))
    verb = _kn(rx.action)
    if rx.medicine_reference:
        verb = _kn("the medicine") + " " + verb
    chunks.append(verb)
    return ", ".join(chunks) + "."


class _LightProcessor:
    """Minimal stand-in for IndicTransToolkit's IndicProcessor (no Windows wheel exists).

    English source: Moses punctuation normalization + tokenization, then the IndicTrans2
    language-tag prefix. Kannada output: rejoin punctuation. The safety checker reads the
    result afterwards, so any processing difference can only cause a fallback, never speech.
    """
    def __init__(self):
        from sacremoses import MosesPunctNormalizer, MosesTokenizer
        self.normalizer, self.tokenizer = MosesPunctNormalizer(lang="en"), MosesTokenizer(lang="en")

    def preprocess_batch(self, batch, src_lang, tgt_lang):
        return [f"{src_lang} {tgt_lang} " + self.tokenizer.tokenize(
            self.normalizer.normalize(text.strip()), escape=False, return_str=True) for text in batch]

    def postprocess_batch(self, batch, lang):
        import re
        out = []
        for text in batch:
            if lang == "kan_Knda":
                text = devanagari_to_kannada(text)
            out.append(re.sub(r"\s+([,.;:!?।])", r"\1", re.sub(r"\s+", " ", text)).strip())
        return out


def devanagari_to_kannada(text: str) -> str:
    """IndicTrans2 decodes Indic targets in Devanagari (script unification); map back.

    Both Unicode blocks follow the ISCII layout, so a fixed offset maps each letter/sign
    (the same rule indic_nlp's UnicodeIndicTransliterator uses). Dandas and digits stay.
    """
    import unicodedata
    chars = []
    for ch in text:
        code = ord(ch)
        if 0x0901 <= code <= 0x0963 or 0x0971 <= code <= 0x097F:
            mapped = chr(code + 0x0380)
            try:
                unicodedata.name(mapped)
                ch = mapped
            except ValueError:
                pass
        chars.append(ch)
    return "".join(chars)


@lru_cache(maxsize=1)
def _load_model(path: str):
    import torch
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
    try:
        from IndicTransToolkit.processor import IndicProcessor
        processor = IndicProcessor(inference=True)
    except ImportError:
        processor = _LightProcessor()

    # Local operator explicitly enrolls an inspected copy of an ai4bharat/indictrans2-en-indic
    # checkpoint (1B on a GPU; the distilled 200M runs on a laptop CPU).
    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    model = AutoModelForSeq2SeqLM.from_pretrained(
        path, trust_remote_code=True, local_files_only=True, torch_dtype=dtype
    ).to(device).eval()
    tokenizer = AutoTokenizer.from_pretrained(path, trust_remote_code=True, local_files_only=True)
    return torch, model, tokenizer, processor, device


def _model_name(path: str) -> str:
    return "IndicTrans2 200M (distilled)" if "200m" in Path(path).name.lower() else "IndicTrans2 1B"


_TRANSLATIONS: dict[tuple[str, str], str] = {}


def _model_translate(path: str, text: str) -> str:
    """Translate one sentence; identical inputs reuse the earlier (deterministic) beam output."""
    key = (path, text)
    if key in _TRANSLATIONS:
        return _TRANSLATIONS[key]
    result = _model_translate_uncached(path, text)
    if len(_TRANSLATIONS) > 2000:
        _TRANSLATIONS.clear()
    _TRANSLATIONS[key] = result
    return result


def _model_translate_uncached(path: str, text: str) -> str:
    with _MODEL_LOCK:
        torch, model, tokenizer, processor, device = _load_model(path)
        prepared = processor.preprocess_batch([text], src_lang="eng_Latn", tgt_lang="kan_Knda")
        inputs = tokenizer(prepared, padding=True, truncation=False, return_tensors="pt").to(device)
        if inputs["input_ids"].shape[-1] > 256:
            raise ValueError("Instruction exceeds the enrolled model context")
        with torch.inference_mode():
            # IndicTrans2's remote code predates the transformers Cache API; the legacy
            # tuple cache it expects is not created by newer versions, so decode uncached.
            tokens = model.generate(**inputs, num_beams=4, max_new_tokens=256, do_sample=False,
                                    use_cache=False)
        decoded = tokenizer.batch_decode(tokens, skip_special_tokens=True, clean_up_tokenization_spaces=True)
        result = processor.postprocess_batch(decoded, lang="kan_Knda")[0].strip()
        if not result:
            raise ValueError("Empty model translation")
        return result


BHASHINI_CONFIG_URL = "https://meity-auth.ulcacontrib.org/ulca/apis/v0/model/getModelsPipeline"
BHASHINI_PIPELINE_ID = "64392f96daac500b55c543cd"  # MeitY pipeline


@lru_cache(maxsize=8)
def bhashini_service(task: str, source: str, target: str | None = None) -> tuple[str, str, str, str]:
    """(inference URL, auth header name, auth value, serviceId) for one task.

    Either set BHASHINI_USER_ID + BHASHINI_ULCA_API_KEY (from your Bhashini profile) and the
    pipeline config is fetched once, or set BHASHINI_INFERENCE_URL, BHASHINI_API_KEY and
    BHASHINI_SERVICE_ID / BHASHINI_TTS_SERVICE_ID by hand.
    """
    manual_service = os.getenv("BHASHINI_TTS_SERVICE_ID" if task == "tts" else "BHASHINI_SERVICE_ID")
    if os.getenv("BHASHINI_INFERENCE_URL") and os.getenv("BHASHINI_API_KEY") and manual_service:
        return os.environ["BHASHINI_INFERENCE_URL"], "Authorization", os.environ["BHASHINI_API_KEY"], manual_service
    import httpx

    language = {"sourceLanguage": source, **({"targetLanguage": target} if target else {})}
    response = httpx.post(BHASHINI_CONFIG_URL, timeout=15,
        headers={"userID": os.environ["BHASHINI_USER_ID"], "ulcaApiKey": os.environ["BHASHINI_ULCA_API_KEY"]},
        json={"pipelineTasks": [{"taskType": task, "config": {"language": language}}],
              "pipelineRequestConfig": {"pipelineId": os.getenv("BHASHINI_PIPELINE_ID", BHASHINI_PIPELINE_ID)}})
    response.raise_for_status()
    data = response.json()
    endpoint = data["pipelineInferenceAPIEndPoint"]
    key = endpoint["inferenceApiKey"]
    service = data["pipelineResponseConfig"][0]["config"][0]["serviceId"]
    return endpoint["callbackUrl"], key["name"], key["value"], service


def bhashini_configured() -> bool:
    return bool((os.getenv("BHASHINI_USER_ID") and os.getenv("BHASHINI_ULCA_API_KEY")) or
                (os.getenv("BHASHINI_INFERENCE_URL") and os.getenv("BHASHINI_API_KEY")))


def _bhashini_translate(text: str) -> str:
    """Bhashini ULCA compute call. Only the simplified English leaves the host."""
    import httpx

    url, header, key, service = bhashini_service("translation", "en", "kn")
    payload = {"pipelineTasks": [{"taskType": "translation", "config": {
                   "language": {"sourceLanguage": "en", "targetLanguage": "kn"}, "serviceId": service}}],
               "inputData": {"input": [{"source": text}]}}
    response = httpx.post(url, json=payload, timeout=10, headers={header: key})
    response.raise_for_status()
    result = response.json()["pipelineResponse"][0]["output"][0]["target"].strip()
    if not result:
        raise ValueError("Empty Bhashini translation")
    return result


def _registers(formal: str) -> tuple[str, str]:
    colloquial = formal.replace("ಆಹಾರ ಸೇವಿಸಿದ ನಂತರ", "ಊಟದ ನಂತರ").replace(
        "ಆಹಾರ ಸೇವಿಸುವ ಮೊದಲು", "ಊಟಕ್ಕೆ ಮೊದಲು").replace("ಪ್ರತಿದಿನ", "ದಿನಕ್ಕೆ")
    return formal, colloquial


def _neural_candidates():
    path = os.environ.get("INDICTRANS2_MODEL_DIR")
    if path and Path(path).is_dir():
        yield _model_name(path), lambda text: _model_translate(path, text)
    if os.getenv("CM_ALLOW_NETWORK_TRANSLATION") == "1" and bhashini_configured():
        yield "Bhashini ULCA", _bhashini_translate


def _protect_drug(rx: ExtractedPrescription, simplified: str, provider) -> str:
    """Send the drug name as a placeholder and restore the verified glossary spelling.

    Neural models transliterate drug names inconsistently; a placeholder (the technique
    IndicTrans2's own toolkit uses for entities) keeps the name exact. The output must
    contain the placeholder exactly once, otherwise the neural rendering is rejected.
    """
    import re
    if not rx.drug_name:
        return provider(simplified)
    pattern = re.compile(rf"\[?\b{re.escape(rx.drug_name)}\b\]?", re.IGNORECASE)
    if len(pattern.findall(simplified)) != 1:
        return provider(simplified)
    output = provider(pattern.sub("<ID1>", simplified))
    marks = re.findall(r"<\s*ID1\s*>", output)
    if len(marks) == 1:
        return re.sub(r"\[\s*<\s*ID1\s*>\s*\]|<\s*ID1\s*>", lambda _m: drug_kannada(rx.drug_name), output)
    if not marks and output.count(drug_kannada(rx.drug_name)) == 1:
        return output  # provider wrote the verified spelling itself
    raise UnverifiedOutput("Drug placeholder lost or duplicated in neural output")


class UnverifiedOutput(ValueError):
    """Neural output exists but cannot be verified (counts as a failed verification)."""


def translate(rx: ExtractedPrescription, simplified: str) -> tuple[str, str, str]:
    """Return (formal, everyday, method). Never raises for provider failures.

    A neural rendering is used only if the independent Kannada reader verifies
    both registers; otherwise the deterministic glossary rendering is returned.
    """
    if rx.unresolved:
        return "", "", "blocked_source"
    from app.services.safety_checker import check

    notes = []
    for name, provider in _neural_candidates():
        try:
            formal, colloquial = _registers(_protect_drug(rx, simplified, provider))
        except UnverifiedOutput:
            notes.append(f"{name} output failed verification")
            continue
        except Exception as exc:  # noqa: BLE001 - any provider failure falls back offline
            log.warning("%s unavailable, using the offline glossary (%s)", name, type(exc).__name__)
            notes.append(f"{name} unavailable")
            continue
        if check(rx, simplified, formal).passed and check(rx, simplified, colloquial).passed:
            return formal, colloquial, f"{name} · Kannada register substitutions · verified"
        notes.append(f"{name} output failed verification")
    method = "offline_glossary_v1"
    if notes:
        method += " (" + "; ".join(notes) + ")"
    return _template(rx, True), _template(rx, False), method
