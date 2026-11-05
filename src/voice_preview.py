"""Render the configured deep narrator auditions without any network calls."""
import copy
import json

from . import tts
from .common import OUT, load_config, log, slugify


def main():
    cfg = load_config()
    folder = OUT / "voice-previews"
    folder.mkdir(parents=True, exist_ok=True)
    samples = []
    for profile in cfg["voice"].get("profiles", []):
        selected = copy.deepcopy(cfg)
        selected["voice"].update(kokoro_voice=profile["voice"], speed=profile.get("speed", 1.02),
                                 pitch_semitones=profile.get("pitch_semitones", 0), profile_name=profile["name"])
        work = folder / slugify(profile["name"])
        work.mkdir(exist_ok=True)
        voice = tts.synthesize(["About four kilobytes. One Moon landing.",
                                "Small memory. Absolutely massive job description.",
                                "Subscribe for the hidden history of everyday tech."], selected, work)
        samples.append({"name": profile["name"], "file": str(voice["wav"]), "seconds": voice["duration"]})
        log(f"Voice audition ready: {voice['wav']}")
    (folder / "auditions.json").write_text(json.dumps(samples, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
