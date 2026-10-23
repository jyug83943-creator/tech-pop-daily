"""Downloads the free Kokoro voice model (about 120 MB, cached by GitHub Actions)."""
import requests

from .common import MODELS, log

BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = {"kokoro-v1.0.int8.onnx": 80_000_000, "voices-v1.0.bin": 25_000_000}


def main():
    MODELS.mkdir(parents=True, exist_ok=True)
    for name, min_size in FILES.items():
        path = MODELS / name
        if path.exists() and path.stat().st_size >= min_size:
            log(f"{name} already present")
            continue
        log(f"Downloading {name} …")
        tmp = path.with_suffix(".part")
        with requests.get(BASE + name, stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
        if tmp.stat().st_size < min_size:
            raise SystemExit(f"{name} download looks incomplete")
        tmp.replace(path)
    log("Voice model ready")


if __name__ == "__main__":
    main()
