"""Synthesize only authorized, exact Kannada bytes. Audio remains private."""
import asyncio
import ctypes as c
import hashlib
import io
import json
import logging
import os
import threading
import wave
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

from app.schemas import SafetyCheckResult

logger = logging.getLogger(__name__)
_native_lock = threading.Lock()
_parler_lock = threading.Lock()


class SafetyBlockedError(ValueError):
    """No current text decision covers these bytes."""


class SpeechUnavailable(RuntimeError):
    """No configured provider produced an audio asset."""


def digest(value: str | bytes) -> str:
    return hashlib.sha256(value.encode("utf-8") if isinstance(value, str) else value).hexdigest()


@dataclass(frozen=True)
class Clip:
    data: bytes
    media_type: str
    provider: str


def _wav(pcm: bytes, rate: int) -> bytes:
    if rate <= 0 or not pcm or len(pcm) % 2:
        raise SpeechUnavailable("Empty or malformed speech waveform")
    output = io.BytesIO()
    with wave.open(output, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        writer.writeframes(pcm)
    return output.getvalue()


def _espeak(text: str) -> Clip:
    import espeakng_loader

    # eSpeak exposes a process-wide voice and callback, both protected by this lock.
    with _native_lock:
        dll = c.CDLL(espeakng_loader.get_library_path())
        callback_type = c.CFUNCTYPE(c.c_int, c.POINTER(c.c_short), c.c_int, c.c_void_p)
        dll.espeak_Initialize.argtypes = [c.c_int, c.c_int, c.c_char_p, c.c_int]
        dll.espeak_SetVoiceByName.argtypes = [c.c_char_p]
        dll.espeak_SetParameter.argtypes = [c.c_int, c.c_int, c.c_int]
        dll.espeak_SetSynthCallback.argtypes = [callback_type]
        dll.espeak_Synth.argtypes = [c.c_char_p,c.c_size_t,c.c_uint,c.c_int,c.c_uint,c.c_uint,c.c_void_p,c.c_void_p]
        data_path = os.fsencode(espeakng_loader.get_data_path())
        rate = dll.espeak_Initialize(2, 0, data_path, 0)
        if rate <= 0:
            raise SpeechUnavailable("Cannot initialize Kannada voice")
        parts = []

        @callback_type
        def collect(wav, size, _events):
            if wav and size:
                parts.append(c.string_at(wav, size * 2))
            return 0

        try:
            if dll.espeak_SetVoiceByName(b"kn") != 0:
                raise SpeechUnavailable("Kannada voice missing")
            dll.espeak_SetParameter(1, 145, 0)  # rate in words per minute
            dll.espeak_SetSynthCallback(collect)
            payload = text.encode("utf-8") + b"\0"
            if dll.espeak_Synth(payload, len(payload), 0, 1, 0, 1, None, None) != 0:
                raise SpeechUnavailable("Synthesis failed")
            return Clip(_wav(b"".join(parts), rate), "audio/wav", "eSpeak NG · kn (offline)")
        finally:
            dll.espeak_Terminate()


@lru_cache(maxsize=1)
def _parler_model(path: str, text_tokenizer_path: str):
    import torch
    from parler_tts import ParlerTTSForConditionalGeneration
    from transformers import AutoTokenizer

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = ParlerTTSForConditionalGeneration.from_pretrained(path, local_files_only=True).to(device).eval()
    tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
    style = AutoTokenizer.from_pretrained(
        text_tokenizer_path or model.config.text_encoder._name_or_path, local_files_only=True)
    return model, tokenizer, style, device


def _parler(text: str) -> Clip:
    import numpy as np
    import torch

    with _parler_lock:
        model, tokenizer, style, device = _parler_model(
            os.environ["INDIC_PARLER_MODEL_DIR"], os.getenv("PARLER_STYLE_TOKENIZER_DIR", ""))
        prompt = tokenizer(text, return_tensors="pt").to(device)
        caption = style(f"{_parler_speaker()} speaks clearly, at a moderate pace in a quiet studio.",
                        return_tensors="pt").to(device)
        with torch.inference_mode():
            out = model.generate(input_ids=caption.input_ids, attention_mask=caption.attention_mask,
                                 prompt_input_ids=prompt.input_ids, prompt_attention_mask=prompt.attention_mask)
        audio = out.detach().cpu().numpy().reshape(-1)
        if not audio.size or not np.isfinite(audio).all() or not np.any(audio):
            raise SpeechUnavailable("Invalid model waveform")
        pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
    return Clip(_wav(pcm, int(model.config.sampling_rate)), "audio/wav", f"Indic Parler-TTS · {_parler_speaker()}")


# Indic Parler-TTS named Kannada voices; PARLER_SPEAKER picks one (default Anu).
PARLER_KANNADA_SPEAKERS = ("Anu", "Chetan", "Suresh", "Vidya")


def _parler_speaker() -> str:
    name = os.getenv("PARLER_SPEAKER", "Anu")
    return name if name in PARLER_KANNADA_SPEAKERS else "Anu"


def _bhashini_configured() -> bool:
    from app.services.translator import bhashini_configured
    return bhashini_configured()


def _bhashini(text: str) -> Clip:
    """Bhashini ULCA TTS (backup). Sends only the already-checked Kannada text."""
    import base64

    import httpx

    from app.services.translator import bhashini_service

    url, header, key, service = bhashini_service("tts", "kn")
    payload = {"pipelineTasks": [{"taskType": "tts", "config": {
                   "language": {"sourceLanguage": "kn"}, "serviceId": service,
                   "gender": os.getenv("BHASHINI_TTS_GENDER", "female"), "samplingRate": 22050}}],
               "inputData": {"input": [{"source": text}]}}
    response = httpx.post(url, json=payload, timeout=20, headers={header: key})
    response.raise_for_status()
    data = base64.b64decode(response.json()["pipelineResponse"][0]["audio"][0]["audioContent"])
    if len(data) < 64 or data[:4] != b"RIFF":
        raise SpeechUnavailable("Bhashini returned no WAV audio")
    return Clip(data, "audio/wav", "Bhashini ULCA TTS · Kannada")


async def _edge_bytes(text: str) -> bytes:
    import edge_tts

    parts = []
    async for chunk in edge_tts.Communicate(text, voice="kn-IN-SapnaNeural").stream():
        if chunk["type"] == "audio":
            parts.append(chunk["data"])
    return b"".join(parts)


def _edge(text: str) -> Clip:
    data = asyncio.run(asyncio.wait_for(_edge_bytes(text), timeout=15))
    return _mp3(data, "Edge TTS · Sapna")


def _mp3(data: bytes, provider: str) -> Clip:
    if len(data) < 128 or not (data.startswith(b"ID3") or data[:1] == b"\xff"):
        raise SpeechUnavailable("Provider returned invalid audio")
    return Clip(data, "audio/mpeg", provider)


def _gtts(text: str) -> Clip:
    from gtts import gTTS

    buffer = io.BytesIO()
    gTTS(text=text, lang="kn", timeout=(4,8)).write_to_fp(buffer)
    return _mp3(buffer.getvalue(), "gTTS · Kannada")


def _mms(text: str) -> Clip:
    from app.services.kannada_voice import synthesize
    samples, rate = synthesize(text)
    return Clip(_wav(samples, rate), "audio/wav", "Kannada MMS · offline neural voice")


def parler_worker_url() -> str | None:
    return os.getenv("PARLER_WORKER_URL") or None


def _parler_worker(text: str) -> Clip:
    """Indic Parler-TTS in its own environment (it pins an older transformers).

    backend/tools/parler_worker.py serves POST /synthesize on 127.0.0.1. Results are cached
    on disk by exact text and speaker, because CPU generation takes tens of seconds.
    """
    import httpx

    speaker = _parler_speaker()
    cache = _parler_cache_path(text, speaker)
    if cache.is_file():
        return Clip(cache.read_bytes(), "audio/wav", f"Indic Parler-TTS · {speaker}")
    response = httpx.post(parler_worker_url().rstrip("/") + "/synthesize", timeout=600,
                          json={"text": text, "speaker": speaker})
    response.raise_for_status()
    data = response.content
    if len(data) < 64 or data[:4] != b"RIFF":
        raise SpeechUnavailable("Parler worker returned no WAV audio")
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(data)
    except OSError:
        pass
    return Clip(data, "audio/wav", f"Indic Parler-TTS · {speaker}")


def _parler_cache_path(text: str, speaker: str) -> Path:
    from app.services.kannada_voice import cache_directory
    return cache_directory() / "parler" / f"{digest(speaker + '|' + text)}.wav"


def preferred_voice() -> str:
    """CM_TTS_VOICE: mms (fast, default), parler (natural, slow on CPU) or bhashini (online)."""
    value = os.getenv("CM_TTS_VOICE", "mms").lower()
    return value if value in {"mms", "parler", "bhashini"} else "mms"


def _synthesize(text: str, *, local_only=False) -> Clip:
    providers = []
    preferred = preferred_voice()
    network = not local_only and os.getenv("CM_ALLOW_NETWORK_TTS") == "1"
    if preferred == "bhashini" and network and _bhashini_configured():
        providers.append(_bhashini)
    if preferred == "parler" and parler_worker_url():
        providers.append(_parler_worker)
    if os.getenv("INDIC_PARLER_MODEL_DIR"):
        providers.append(_parler)
    from app.services.kannada_voice import voice_directory
    if (voice_directory() / "model.safetensors").is_file():
        providers.append(_mms)
    if network:
        if _bhashini_configured() and _bhashini not in providers:
            providers.append(_bhashini)
        providers.extend([_edge, _gtts])
    providers.append(_espeak)
    for provider in providers:
        try:
            return provider(text)
        except Exception as exc:
            logger.warning("Speech provider %s unavailable (%s)", provider.__name__, type(exc).__name__)
    raise SpeechUnavailable("No Kannada speech provider available")


def synthesize_scan_summary(transcript: str) -> Clip:
    return _synthesize(transcript, local_only=True)


def generate_audio(text: str, safety_result: SafetyCheckResult) -> Clip:
    if not safety_result.passed or not text or digest(text) != safety_result.checked_text_sha256:
        raise SafetyBlockedError("Exact instruction text has no passing safety decision")
    return _synthesize(text)


def generate_education_audio(rx, release: dict, safety_result: SafetyCheckResult, instruction_text: str) -> Clip:
    from app.services.amr_engine import amr_guidance, speakable

    current = amr_guidance(rx)
    if (not safety_result.passed or digest(instruction_text) != safety_result.checked_text_sha256
            or not speakable(current)
            or current.get("message_sha256") != release.get("message_sha256")
            or not current.get("kannada")):
        raise SafetyBlockedError("Education release is unavailable")
    return _synthesize(current["kannada"])


def playback_allowed(text_hash: str, audio_hash: str, purpose: str, provider: str) -> bool:
    mode = os.getenv("CM_AUDIO_MODE", "research")
    if mode == "research":
        return True
    manifest = os.getenv("CM_AUDIO_REVIEWS")
    if mode != "reviewed" or not manifest:
        return False
    try:
        reviews = json.loads(Path(manifest).read_text(encoding="utf-8"))
        for item in reviews:
            if (item["text_sha256"] == text_hash and item["audio_sha256"] == audio_hash
                    and item["purpose"] == purpose and item["provider"] == provider
                    and item["state"] == "approved" and item["clinical_reviewer"].strip()
                    and len(set(x.strip() for x in item["kannada_listeners"] if x.strip())) >= 2
                    and date.fromisoformat(item["expires"]) >= date.today()):
                return True
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return False
    return False
