"""Download IndicTrans2 (200M distilled) and Indic Parler-TTS, then write local.env.

Both ai4bharat models are gated on Hugging Face: sign in at huggingface.co, open each model
page below and click "Agree and access", then run this script (it asks for your HF token once).

    https://huggingface.co/ai4bharat/indictrans2-en-indic-dist-200M
    https://huggingface.co/ai4bharat/indic-parler-tts

Usage:  .venv\\Scripts\\python.exe backend\\tools\\setup_models.py [--root D:\\CM-models]
"""
import argparse
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
MODELS = {
    "indictrans2": ("ai4bharat/indictrans2-en-indic-dist-200M", "indictrans2-en-indic-dist-200M",
                    ["*.json", "*.py", "model.SRC", "model.TGT", "model.safetensors"]),
    "parler": ("ai4bharat/indic-parler-tts", "indic-parler-tts", None),
}
DESCRIPTION_TOKENIZER = ("google/flan-t5-large",
                         ["tokenizer_config.json", "tokenizer.json", "spiece.model", "special_tokens_map.json"])


def ensure_login():
    from huggingface_hub import login, whoami
    try:
        return whoami()["name"]
    except Exception:
        print("\nHugging Face sign-in needed (the ai4bharat models are gated).")
        print("Create a READ token at https://huggingface.co/settings/tokens and paste it below.\n")
        login(add_to_git_credential=False)
        return whoami()["name"]


def download(repo, target, patterns):
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import GatedRepoError
    print(f"\nDownloading {repo} -> {target}")
    try:
        snapshot_download(repo, local_dir=target, allow_patterns=patterns)
    except GatedRepoError:
        sys.exit(f"Access to {repo} is not granted yet. Open https://huggingface.co/{repo}, "
                 "click 'Agree and access', then run this script again.")


def write_env(values):
    path = PROJECT / "local.env"
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else [
        "# Local settings for the Kannada assistant (read at startup; real env vars win).",
        "# Voice: mms (fast, offline) | parler (natural, ~1 min per instruction on CPU) | bhashini",
        "CM_TTS_VOICE=mms",
        "# Bhashini: register free at https://bhashini.gov.in/ulca, open Profile, copy User ID + ULCA API key",
        "# below, then set both switches to 1 (translation and/or speech) and restart.",
        "BHASHINI_USER_ID=",
        "BHASHINI_ULCA_API_KEY=",
        "CM_ALLOW_NETWORK_TRANSLATION=0",
        "CM_ALLOW_NETWORK_TTS=0",
    ]
    keys = {line.split("=", 1)[0].strip(): i for i, line in enumerate(lines) if "=" in line}
    for key, value in values.items():
        entry = f"{key}={value}"
        if key in keys:
            lines[keys[key]] = entry
        else:
            lines.append(entry)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nWrote {path}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="D:/CM-models")
    parser.add_argument("--only", choices=sorted(MODELS), action="append")
    args = parser.parse_args()
    root = Path(args.root)
    root.mkdir(parents=True, exist_ok=True)
    print("Signed in to Hugging Face as", ensure_login())
    env = {}
    for name in args.only or MODELS:
        repo, folder, patterns = MODELS[name]
        target = root / folder
        download(repo, target, patterns)
        if name == "indictrans2":
            env["INDICTRANS2_MODEL_DIR"] = str(target)
        else:
            from huggingface_hub import snapshot_download
            snapshot_download(DESCRIPTION_TOKENIZER[0], local_dir=target / "description_tokenizer",
                              allow_patterns=DESCRIPTION_TOKENIZER[1])
            env["PARLER_MODEL_DIR"] = str(target)
            env["PARLER_WORKER_URL"] = "http://127.0.0.1:8765"
            env["PARLER_PYTHON"] = str(root / "parler-venv" / "Scripts" / "python.exe")
    write_env(env)
    print("Done. Start the app with start.bat; it also starts the Parler voice worker.")


if __name__ == "__main__":
    main()
