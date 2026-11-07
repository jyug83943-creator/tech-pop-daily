"""Shared reusable production settings and starter creation. Does not publish.

python -m src.creative presets
python -m src.creative init assets/my-short.json --topic "Computer mouse" --preset kinetic-tech
"""
import argparse
import copy
import json
import math
import re
from pathlib import Path

from .common import ASSETS, slugify


EDIT_DEFAULTS = {"zoom_amount": .04, "fade_every": 3}
CAPTION_DEFAULTS = {"theme": 0, "max_words": 3, "max_chars": 14, "width": 860, "y": 1380}


def _bounded(options, name, low, high, integer=False):
    value = options[name]
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or not low <= value <= high
            or (integer and not isinstance(value, int))):
        raise ValueError(f"{name} must be {'an integer' if integer else 'a number'} between {low} and {high}")


def presets():
    return json.loads((ASSETS / "creative_presets.json").read_text(encoding="utf-8"))


def crop_position(value=(.5, .5)):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError("crop_position needs two numbers between 0 and 1")
    position = tuple(float(v) for v in value)
    if not all(math.isfinite(v) and 0 <= v <= 1 for v in position):
        raise ValueError("crop_position needs two numbers between 0 and 1")
    return position


def configure(cfg, plan=None):
    result = copy.deepcopy(cfg)
    selection = (plan or {}).get("creative", {})
    name = selection.get("preset", cfg.get("creative", {}).get("preset", "kinetic-tech"))
    catalog = presets()
    if name not in catalog:
        raise ValueError(f"Unknown creative preset: {name}")
    result["creative"] = {"preset": name}
    result["cartoon"] = dict(catalog[name]["cartoon"], **result.get("cartoon", {}))
    # A plan's explicit preset overrides palette defaults; its individual settings win last.
    if selection.get("preset"):
        result["cartoon"].update(catalog[name]["cartoon"])
    for section, defaults in (("editing", EDIT_DEFAULTS), ("captions", CAPTION_DEFAULTS)):
        result[section] = dict(defaults, **catalog[name].get(section, {}))
        result[section].update(cfg.get(section, {}))
        if selection.get("preset"):
            result[section].update(catalog[name].get(section, {}))
        result[section].update(selection.get(section, {}))
    _bounded(result["editing"], "zoom_amount", 0, .12)
    _bounded(result["editing"], "fade_every", 0, 20, integer=True)
    for key, low, high in (("theme", 0, 5), ("max_words", 1, 4), ("max_chars", 8, 30),
                           ("width", 400, 900), ("y", 1300, 1450)):
        _bounded(result["captions"], key, low, high, integer=True)
    for section in ("cartoon", "visuals"):
        result.setdefault(section, {}).update(selection.get(section, {}))
    return result


def caption_options(cfg):
    """One caption recipe for automatic videos and researched storyboards."""
    options = configure(cfg)["captions"]
    return {"cap_y": options["y"], "theme": options["theme"],
            "max_words": options["max_words"], "max_chars": options["max_chars"],
            "caption_width": options["width"]}


def cartoon_settings(cfg=None, script=None):
    cfg = configure(cfg or {})
    options = dict(cfg["cartoon"])
    prop = options.get("prop", "auto")
    if prop == "auto":
        text = " ".join(str((script or {}).get(k, "")) for k in ("topic", "title", "category")).lower()
        prop = ("mouse" if re.search(r"\b(mouse|mice)\b", text) else
                "network" if re.search(r"\b(network|internet|web|wireless|email|messaging)\b", text) else
                "screen" if re.search(r"\b(screen|monitor|display|browser|software)\b", text) else "chip")
    if prop not in ("chip", "mouse", "network", "screen"):
        raise ValueError(f"Unknown cartoon prop: {prop}")
    options.update(prop=prop, fullscreen=cfg.get("visuals", {}).get("fullscreen", False))
    options.pop("enabled", None)
    return options


def production_record(cfg, script=None):
    return {"preset": cfg.get("creative", {}).get("preset", "kinetic-tech"),
            "cartoon": cfg.get("cartoon", {}).get("enabled", False),
            "animated_edit": cfg.get("visuals", {}).get("animated_edit", True),
            "fullscreen": cfg.get("visuals", {}).get("fullscreen", False),
            "captions": True, "sound_effects": cfg.get("cartoon", {}).get("enabled", False),
            "editing_settings": configure(cfg)["editing"],
            "caption_settings": configure(cfg)["captions"],
            "cartoon_settings": cartoon_settings(cfg, script)}


def scaffold(path, topic, preset):
    if preset not in presets():
        raise ValueError(f"Unknown preset: {preset}")
    data = {"name": slugify(path.stem), "status": "draft: add researched sources, assets and narration before rendering",
            "creative": {"preset": preset, "cartoon": {"prop": "auto"}}, "assets": {},
            "script": {"topic": topic, "title": "", "label": "", "description": "", "tags": [],
                       "origin": "researched archival edit", "source_name": "", "source_url": "", "sentences": []}}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("presets")
    create = commands.add_parser("init")
    create.add_argument("destination", type=Path)
    create.add_argument("--topic", required=True)
    create.add_argument("--preset", default="kinetic-tech")
    args = parser.parse_args()
    if args.command == "presets":
        for name, value in presets().items():
            print(f"{name}: {value['description']}")
    else:
        scaffold(args.destination, args.topic, args.preset)
        print(f"Created {args.destination}; add verified sources and narration, then use src.storyboard. Nothing published.")


if __name__ == "__main__":
    main()
