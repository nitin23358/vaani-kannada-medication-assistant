"""Local MMS synthesis of the checked text, with explicit spoken numbers and clause pauses."""
import hashlib
import json
import logging
import os
import re
from functools import lru_cache
from pathlib import Path
from collections import OrderedDict
from threading import Lock, Thread

import numpy as np

DEFAULT_VOICE = Path(__file__).resolve().parents[2] / "runtime" / "mms-kan"
lock = Lock()
logger = logging.getLogger(__name__)
SPEAKING_RATE = 0.92
# Synthesis costs ~2 s of CPU per clause, and prescriptions reuse the same clauses
# ("ಊಟದ ನಂತರ", AMR advice). Clause waveforms are cached in memory and on disk,
# keyed by voice + rate + exact clause text, so repeats are instant.
_memory: "OrderedDict[str, np.ndarray]" = OrderedDict()
MEMORY_CLAUSES = 512
NUMBERS = dict(enumerate("ಸೊನ್ನೆ ಒಂದು ಎರಡು ಮೂರು ನಾಲ್ಕು ಐದು ಆರು ಏಳು ಎಂಟು ಒಂಬತ್ತು ಹತ್ತು ಹನ್ನೊಂದು ಹನ್ನೆರಡು ಹದಿಮೂರು ಹದಿನಾಲ್ಕು ಹದಿನೈದು ಹದಿನಾರು ಹದಿನೇಳು ಹದಿನೆಂಟು ಹತ್ತೊಂಬತ್ತು".split()))
NUMBERS.update({20:"ಇಪ್ಪತ್ತು",25:"ಇಪ್ಪತ್ತೈದು",30:"ಮೂವತ್ತು",40:"ನಲವತ್ತು",50:"ಐವತ್ತು",60:"ಅರವತ್ತು",
                70:"ಎಪ್ಪತ್ತು",75:"ಎಪ್ಪತ್ತೈದು",80:"ಎಂಬತ್ತು",90:"ತೊಂಬತ್ತು",100:"ನೂರು",125:"ನೂರ ಇಪ್ಪತ್ತೈದು",
                200:"ಇನ್ನೂರು",250:"ಇನ್ನೂರ ಐವತ್ತು",300:"ಮುನ್ನೂರು",400:"ನಾನೂರು",500:"ಐನೂರು",
                600:"ಆರುನೂರು",650:"ಆರುನೂರ ಐವತ್ತು",750:"ಏಳುನೂರ ಐವತ್ತು",1000:"ಒಂದು ಸಾವಿರ"})


def voice_directory():
    return Path(os.getenv("CM_MMS_MODEL_DIR", DEFAULT_VOICE))


def spoken_number(match):
    integer, _, fraction = match.group().partition(".")
    if integer != str(int(integer)) or int(integer) not in NUMBERS:
        raise ValueError("Number requires the fallback voice")
    words = NUMBERS[int(integer)]
    if fraction:
        words += " ದಶಮಾಂಶ " + " ".join(NUMBERS[int(digit)] for digit in fraction)
    return words


@lru_cache(maxsize=1)
def load(directory):
    vocab = json.loads((directory / "vocab.json").read_text("utf-8"))
    config = json.loads((directory / "config.json").read_text("utf-8"))
    import torch
    from transformers import VitsModel
    model = VitsModel.from_pretrained(directory, local_files_only=True, use_safetensors=True).eval()
    model.speaking_rate = SPEAKING_RATE
    return model, vocab, int(config["sampling_rate"])


def cache_directory():
    runtime = Path(os.getenv("CM_RUNTIME_DIR", str(Path(__file__).resolve().parents[2] / "runtime")))
    return Path(os.getenv("CM_TTS_CACHE_DIR", runtime / "tts-cache"))


def _key(directory, clause):
    return hashlib.sha256(f"{Path(directory).name}|{SPEAKING_RATE}|{clause}".encode("utf-8")).hexdigest()


def _cached(key):
    if key in _memory:
        _memory.move_to_end(key)
        return _memory[key]
    path = cache_directory() / f"{key}.npy"
    try:
        sample = np.load(path, allow_pickle=False)
    except (OSError, ValueError):
        return None
    if sample.dtype != np.float32 or sample.ndim != 1 or not sample.size or not np.isfinite(sample).all():
        return None
    _remember(key, sample)
    return sample


def _remember(key, sample):
    _memory[key] = sample
    _memory.move_to_end(key)
    while len(_memory) > MEMORY_CLAUSES:
        _memory.popitem(last=False)


def _store(key, sample):
    _remember(key, sample)
    try:
        folder = cache_directory()
        folder.mkdir(parents=True, exist_ok=True)
        temp = folder / f"{key}.{os.getpid()}.tmp.npy"
        np.save(temp, sample, allow_pickle=False)
        os.replace(temp, folder / f"{key}.npy")
    except OSError as exc:
        logger.warning("Voice cache write failed (%s)", type(exc).__name__)


def warm_up(texts=()):
    """Load the voice and pre-record fixed messages, so the first patient waits less."""
    directory = voice_directory()
    if not (directory / "model.safetensors").is_file():
        return
    try:
        with lock:
            load(directory)
        for text in texts:
            try:
                synthesize(text)
            except Exception as exc:  # a warm-up miss only costs speed
                logger.info("Voice warm-up skipped a message (%s)", type(exc).__name__)
    except Exception as exc:
        logger.warning("Voice warm-up failed (%s)", type(exc).__name__)


def warm_up_in_background(texts=()):
    Thread(target=warm_up, args=(tuple(texts),), name="kannada-voice-warmup", daemon=True).start()


def synthesize(text):
    import torch
    # Zero-width joiners only change glyph shape; brackets are spoken as a pause.
    text = text.replace("\u200c", "").replace("\u200d", "")
    expanded = re.sub(r"[0-9]+(?:\.[0-9]+)?", spoken_number, text)
    clauses = [part.strip() for part in re.split(r"[,.;!?।\n()]+", expanded) if part.strip()]
    # A bracketed Latin name repeats the Kannada transliteration just spoken; skip it.
    clauses = [c for c in clauses if not re.fullmatch(r"[A-Za-z0-9 .+-]+", c)]
    if not clauses:
        raise ValueError("No pronounceable text")
    with lock:
        directory = voice_directory()
        model, vocab, rate = load(directory)
        pieces = []
        for clause in clauses:
            key = _key(directory, clause)
            sample = _cached(key)
            if sample is not None:
                if pieces:
                    pieces.append(np.zeros(round(.25 * rate), dtype=np.float32))
                pieces.append(sample)
                continue
            # Use the checkpoint's VITS blank-interleaving convention. An unknown
            # symbol rejects the entire voice attempt so no clinical word disappears.
            ids = [vocab["'"]]
            for char in clause:
                ids.extend((vocab[char], vocab["'"]))
            tokens = torch.tensor([ids], dtype=torch.long)
            with torch.inference_mode():
                sample = model(tokens).waveform.squeeze(0).numpy()
            if not sample.size or not np.isfinite(sample).all() or np.max(np.abs(sample)) < .001:
                raise ValueError("Invalid neural waveform")
            sample = sample.astype(np.float32, copy=False)
            _store(key, sample)
            if pieces:
                pieces.append(np.zeros(round(.25 * rate), dtype=np.float32))
            pieces.append(sample)
        audio = np.concatenate(pieces)
        audio = audio * (.9 / max(.9, float(np.max(np.abs(audio)))))
        return (audio * 32767).astype("<i2").tobytes(), rate

