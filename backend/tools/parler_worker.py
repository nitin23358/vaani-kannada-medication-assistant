"""Indic Parler-TTS worker. Runs in its own environment (parler-tts pins transformers 4.46.1).

    D:\\CM-models\\parler-venv\\Scripts\\python.exe backend\\tools\\parler_worker.py ^
        --model D:\\CM-models\\indic-parler-tts --port 8765

POST /synthesize {"text": "...", "speaker": "Anu"} -> audio/wav. GET /health -> JSON.
Listens on 127.0.0.1 only. The main app sends only text its safety gate has already passed.
"""
import argparse
import io
import json
import re
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SPEAKERS = {"Anu", "Chetan", "Suresh", "Vidya"}
lock = threading.Lock()
state = {"model": None, "error": None}


def load(path):
    import torch
    from parler_tts import ParlerTTSForConditionalGeneration
    from transformers import AutoTokenizer

    torch.set_num_threads(max(1, (torch.get_num_threads() or 4)))
    model = ParlerTTSForConditionalGeneration.from_pretrained(path).eval()
    prompt_tokenizer = AutoTokenizer.from_pretrained(path)
    description_tokenizer = AutoTokenizer.from_pretrained(_description_tokenizer(path, model))
    return torch, model, prompt_tokenizer, description_tokenizer


def _description_tokenizer(path, model):
    # The caption tokenizer is flan-t5-large's; setup_models.ps1 saves it beside the model.
    import os
    local = os.path.join(path, "description_tokenizer")
    return local if os.path.isfile(os.path.join(local, "tokenizer_config.json")) else \
        model.config.text_encoder._name_or_path


def synthesize(text, speaker):
    import numpy as np

    torch, model, prompt_tok, desc_tok = state["model"]
    description = (f"{speaker} speaks slowly and clearly in a close-sounding, quiet recording "
                   "with very clear audio and no background noise.")
    pieces = []
    rate = model.config.sampling_rate
    # One clause at a time keeps memory low on a CPU and gives natural pauses.
    for clause in [c.strip() for c in re.split(r"[,.;!?।\n]+", text) if c.strip()]:
        d = desc_tok(description, return_tensors="pt")
        p = prompt_tok(clause, return_tensors="pt")
        with torch.inference_mode():
            out = model.generate(input_ids=d.input_ids, attention_mask=d.attention_mask,
                                 prompt_input_ids=p.input_ids, prompt_attention_mask=p.attention_mask)
        audio = out.cpu().numpy().reshape(-1).astype("float32")
        if not audio.size or not np.isfinite(audio).all() or np.max(np.abs(audio)) < 1e-3:
            raise ValueError("Invalid waveform")
        if pieces:
            pieces.append(np.zeros(int(0.25 * rate), dtype="float32"))
        pieces.append(audio)
    if not pieces:
        raise ValueError("No pronounceable text")
    audio = np.concatenate(pieces)
    audio = audio * (0.9 / max(0.9, float(np.max(np.abs(audio)))))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((audio * 32767).astype("<i2").tobytes())
    return buffer.getvalue()


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, kind="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, json.dumps({"ready": state["model"] is not None, "error": state["error"],
                                        "speakers": sorted(SPEAKERS)}).encode())
        else:
            self._send(404, b"{}")

    def do_POST(self):
        if self.path != "/synthesize":
            return self._send(404, b"{}")
        try:
            body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 20000)))
            text = str(body["text"])[:1500]
            speaker = body.get("speaker") if body.get("speaker") in SPEAKERS else "Anu"
        except (ValueError, KeyError):
            return self._send(400, b'{"error":"bad request"}')
        if state["model"] is None:
            return self._send(503, json.dumps({"error": state["error"] or "loading"}).encode())
        try:
            with lock:
                data = synthesize(text, speaker)
        except Exception as exc:  # noqa: BLE001 - report, the app falls back to another voice
            return self._send(500, json.dumps({"error": type(exc).__name__}).encode())
        self._send(200, data, "audio/wav")

    def log_message(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    def warm():
        try:
            state["model"] = load(args.model)
            print("Parler worker ready", flush=True)
        except Exception as exc:  # noqa: BLE001
            state["error"] = f"{type(exc).__name__}: {exc}"
            print("Parler worker failed to load:", state["error"], flush=True)

    threading.Thread(target=warm, daemon=True).start()
    print(f"Parler worker on http://127.0.0.1:{args.port} (loading model...)", flush=True)
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
