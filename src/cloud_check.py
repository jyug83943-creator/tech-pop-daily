"""Offline browser/FFmpeg smoke check. Never uploads or changes posting history."""
import hashlib
import json

from PIL import Image

from .cartoon import render
from .common import ASSETS, ROOT, run
from .creative import CARTOON_PROPS, cartoon_settings
from .editing_check import check_transitions, check_master_timeline, check_looks


def main():
    destination = ROOT / ".runtime/cloud-check"
    destination.mkdir(parents=True, exist_ok=True)
    filters = run(["ffmpeg", "-hide_banner", "-filters"]).stdout
    encoders = run(["ffmpeg", "-hide_banner", "-encoders"]).stdout
    for name in ("subtitles", "loudnorm", "overlay", "zoompan"):
        if name not in filters:
            raise RuntimeError(f"Missing FFmpeg filter: {name}")
    if "libx264" not in encoders:
        raise RuntimeError("Missing H.264 encoder")
    for name in ("brand_mark.png", "fonts/Poppins-ExtraBold.ttf", "fonts/Anton-Regular.ttf"):
        if not (ASSETS / name).is_file():
            raise RuntimeError(f"Missing production asset: {name}")
    # Synthetic timing exercises animation only; it is never used as a story.
    voice = {"sentences": [{"start": 0}, {"start": 1.2}, {"start": 2.4}]}
    result = {"ffmpeg": "pass", "assets": "pass", "transitions": check_transitions(), "props": {}}
    result["master_timeline"] = check_master_timeline()
    result["looks"] = check_looks()
    for prop in CARTOON_PROPS:
        work = destination / prop
        options = cartoon_settings({"visuals": {"fullscreen": True}, "cartoon": {"prop": prop}},
                                   {"sentences": [{"text": "The device."}, {"text": "The network."},
                                                   {"text": "That software needs a nap.", "kind": "humor"}]})
        render(voice, 3.9, work, stills_only=True, options=options)
        hashes = []
        for frame in sorted((work / "cartoon_stills").glob("*.png")):
            with Image.open(frame) as image:
                if image.size != (1080, 1920) or image.mode != "RGBA":
                    raise RuntimeError(f"Unexpected cartoon format: {frame}")
                low, high = image.getchannel("A").getextrema()
                if low != 0 or high == 0:
                    raise RuntimeError(f"Missing transparent animated subject: {frame}")
                hashes.append(hashlib.sha256(image.tobytes()).hexdigest())
        if len(hashes) != 3 or len(set(hashes)) != 3:
            raise RuntimeError(f"Missing or static cartoon frames: {prop}")
        result["props"][prop] = "pass"
    (destination / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
