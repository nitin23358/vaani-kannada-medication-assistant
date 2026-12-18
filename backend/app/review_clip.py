"""Export a quarantined local recording for independent human listening review."""
import argparse
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from app.services.tts_service import digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record_id")
    parser.add_argument("--purpose", choices=("instruction","amr"), default="instruction")
    parser.add_argument("--out", type=Path, required=True, help="New file for the private recording")
    args = parser.parse_args()
    runtime = Path(os.getenv("CM_RUNTIME_DIR", str(Path(__file__).resolve().parents[1] / "runtime")))
    uri = (runtime / "audit.sqlite3").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        asset = db.execute("SELECT * FROM clips WHERE record=? AND purpose=?",
                           (args.record_id, args.purpose)).fetchone()
    if not asset:
        parser.error("No rendered asset for this record and purpose")
    if digest(asset["data"]) != asset["audio_hash"]:
        parser.error("Recording digest mismatch")
    suffix = ".wav" if asset["media"] == "audio/wav" else ".mp3"
    if args.out.suffix.lower() != suffix:
        parser.error(f"Use a {suffix} destination for this recording")
    with args.out.open("xb") as output:
        output.write(asset["data"])
    print(json.dumps({"purpose":args.purpose, "provider":asset["provider"], "media_type":asset["media"],
                      "text_sha256":asset["text_hash"], "audio_sha256":asset["audio_hash"],
                      "state":"pending_review", "clinical_reviewer":None,
                      "kannada_listeners":[], "expires":None}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
