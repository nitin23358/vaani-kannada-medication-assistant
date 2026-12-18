"""Load KEY=VALUE settings from <project>/local.env (model paths, voice choice, Bhashini keys).

Real environment variables win. The file stays on this computer; do not commit it.
"""
import os
from pathlib import Path

PATH = Path(__file__).resolve().parents[2] / "local.env"


def load(path: Path = PATH) -> dict:
    if os.getenv("CM_NO_LOCAL_ENV") == "1" or not path.is_file():
        return {}
    loaded = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        value = value.strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value
            loaded[key] = value
    return loaded
