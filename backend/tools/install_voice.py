"""Install the pinned non-commercial Kannada MMS voice for local research use."""
import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from urllib.request import urlopen

REPO = "facebook/mms-tts-kan"
REVISION = "30e3c5d533e8c559c10bf0d25637fea51b95bd7c"
DEST = Path(__file__).resolve().parents[1] / "runtime" / "mms-kan"


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    base = f"https://huggingface.co/{REPO}/resolve/{REVISION}"
    with urlopen(f"https://huggingface.co/api/models/{REPO}/revision/{REVISION}?blobs=true", timeout=40) as stream:
        files = {item["rfilename"]:item for item in json.load(stream)["siblings"]}
    with tempfile.TemporaryDirectory(dir=DEST) as directory:
        for filename in ("vocab.json","config.json","tokenizer_config.json","special_tokens_map.json","model.safetensors"):
            output = Path(directory) / Path(filename).name
            with urlopen(f"{base}/{filename}", timeout=120) as stream, output.open("wb") as writer:
                shutil.copyfileobj(stream, writer)
            record = files[filename]
            if output.stat().st_size != record["size"]:
                raise ValueError("Download size mismatch for " + filename)
            if "lfs" in record and hashlib.sha256(output.read_bytes()).hexdigest() != record["lfs"]["sha256"]:
                raise ValueError("Checksum mismatch for " + filename)
        for source in Path(directory).iterdir():
            staged = DEST / (source.name + ".part")
            shutil.copyfile(source, staged)
            staged.replace(DEST / source.name)
    print("Installed Kannada MMS voice at", DEST)


if __name__ == "__main__":
    main()

