"""Shared reusable production settings and starter creation. Does not publish.

python -m src.creative presets
python -m src.creative init assets/my-short.json --topic "Computer mouse" --preset kinetic-tech
"""
import argparse
import copy
import json
import math
import re
import hashlib
import random
from pathlib import Path

from .common import ASSETS, slugify


# Shaped reveals rendered with ffmpeg xfade over the previous shot's held last frame.
XFADE_TRANSITIONS = {"wipe": "wipeleft", "zoom": "zoomin", "iris": "circleopen",
                     "pixelize": "pixelize", "flash": "fadewhite", "whip": "hblur",
                     "radial": "radial", "curtain": "horzopen", "squeeze": "squeezeh", "swipe": "smoothleft",
                     "diamond": "diagtl", "rect": "rectcrop"}
TRANSITIONS = ("cut", "fade-in", "dip", "slide-left", "slide-right", "dissolve", *XFADE_TRANSITIONS)
EDIT_DEFAULTS = {"zoom_amount": .04, "fade_every": 3, "transition_cycle": [], "transition_seconds": .18,
                 "camera_curve": "linear"}
CAPTION_DEFAULTS = {"theme": 0, "max_words": 3, "max_chars": 14, "width": 860, "y": 1380,
                    "font_name": "", "accent_hex": "", "entrance": 0, "pattern": "outline",
                    "layout": "center", "casing": "upper", "headline_style": "filled", "headline_seconds": 2.4}
FONTS = ("Poppins Black", "Anton", "Poppins ExtraBold", "Poppins SemiBold")
PALETTES = [("#ffe259", "#42d9fa"), ("#ff9ad5", "#95f9cf"), ("#a9d4ff", "#ffce85"),
            ("#b4ffa0", "#ab9eff"), ("#ffd0a1", "#69ddeb"), ("#dec2ff", "#ffe36d")]
# Whole-frame looks. Captions and the cartoon sit above the grade, so they stay crisp.
GRADES = {
    "clean": "eq=contrast=1.04:saturation=1.02,unsharp=5:5:0.30:5:5:0",
    "punchy": "eq=contrast=1.12:saturation=1.22:brightness=-0.02,unsharp=5:5:0.6",
    "warm-film": "colorbalance=rs=.08:gs=.02:bs=-.07,eq=contrast=1.06:saturation=0.95,noise=alls=7:allf=t,vignette=PI/5",
    "cool-steel": "colorbalance=rs=-.05:bs=.09,eq=contrast=1.10:saturation=0.85,vignette=PI/6",
    "noir": "hue=s=0,eq=contrast=1.22:brightness=-0.03,noise=alls=9:allf=t,vignette=PI/4",
    "faded-print": "curves=all='0/0.07 1/0.94',eq=saturation=0.80,colorbalance=rs=.03:bs=.02",
}
FRAMES = ("full", "letterbox", "inset")
CAPTION_ZONES = {"low": 1380, "high-low": 1300, "mid": 1060}
MASCOT_SIZES = {"full": 1.0, "compact": .78, "peek": .62}
HUMOR_MODES = ("dry understatement", "playful object personification", "expectation versus reality",
               "a relatable everyday comparison", "a deadpan reaction", "a short setup with a callback")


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
    result["creative"] = dict(cfg.get("creative", {}), preset=name)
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
    _bounded(result["editing"], "transition_seconds", .067, .35)
    cycle = result["editing"]["transition_cycle"]
    if not isinstance(cycle, list) or any(t not in TRANSITIONS for t in cycle):
        raise ValueError(f"transition_cycle must be a list of supported transitions: {TRANSITIONS}")
    if result["editing"]["camera_curve"] not in ("linear", "ease"):
        raise ValueError("camera_curve must be linear or ease")
    for key, low, high in (("theme", 0, 7), ("max_words", 1, 4), ("max_chars", 8, 30),
                           ("width", 400, 900), ("y", 1000, 1450), ("entrance", 0, 5)):
        _bounded(result["captions"], key, low, high, integer=True)
    cap = result["captions"]
    _bounded(cap, "headline_seconds", 1, 4.5)
    if cap["layout"] not in ("center", "left") or cap["casing"] not in ("upper", "natural"):
        raise ValueError("Caption layout must be center or left; casing must be upper or natural")
    if cap["headline_style"] not in ("filled", "minimal", "underline"):
        raise ValueError("headline_style must be filled, minimal or underline")
    if result["cartoon"].get("stage_layout", "presenter") not in ("presenter", "gallery", "comic"):
        raise ValueError("stage_layout must be presenter, gallery or comic")
    if cap["font_name"] and cap["font_name"] not in FONTS:
        raise ValueError("Caption font must be a bundled font")
    if cap["accent_hex"] and not re.fullmatch(r"#[0-9a-fA-F]{6}", cap["accent_hex"]):
        raise ValueError("Caption accent_hex must be #RRGGBB")
    if cap["pattern"] not in ("outline", "box", "shadow"):
        raise ValueError("Caption pattern must be outline, box or shadow")
    for section in ("cartoon", "visuals"):
        result.setdefault(section, {}).update(selection.get(section, {}))
    return result


def for_reel(cfg, identity, recent=(), preset=None):
    """Mix coordinated ingredients; avoid consecutive repeats in visible dimensions.

    Keep the resolved recipe in the artifact/history so a look can be reproduced.
    This creates variety, not a claim that any combination wins audience retention.
    """
    rng = random.Random(str(identity))
    previous = recent[-1] if recent else {}
    def choose(key, values):
        pool = [v for v in values if v != previous.get(key)]
        return rng.choice(pool or list(values))
    recipe = {"preset": preset or choose("preset", list(presets())),
              "font_name": choose("font_name", FONTS),
              "palette": choose("palette", list(range(len(PALETTES)))),
              "entrance": choose("entrance", list(range(6))),
              "pattern": choose("pattern", ["outline", "box", "shadow"]),
              "humor": choose("humor", HUMOR_MODES),
              "grade": choose("grade", list(GRADES)), "frame": choose("frame", FRAMES),
              "caption_zone": choose("caption_zone", list(CAPTION_ZONES)),
              "mascot": choose("mascot", list(MASCOT_SIZES)), "seed": str(identity)}
    closings = cfg.get("engagement", {}).get("end_overlays") or []
    if closings:
        recipe["closing"] = choose("closing", closings)
    result = configure(cfg, {"creative": {"preset": recipe["preset"]}})
    accent, secondary = PALETTES[recipe["palette"]]
    result["captions"].update(font_name=recipe["font_name"], accent_hex=accent,
                               entrance=recipe["entrance"], pattern=recipe["pattern"],
                               y=CAPTION_ZONES[recipe["caption_zone"]])
    result["cartoon"].update(accent=accent, secondary=secondary, tunic=secondary,
                              host_scale=MASCOT_SIZES[recipe["mascot"]],
                              seed=int(hashlib.sha256(str(identity).encode()).hexdigest()[:6], 16))
    # Art direction chooses the transition family; each reel varies its order.
    families = {"kinetic-tech": ["cut", "slide-left", "slide-right", "wipe", "zoom", "dissolve"],
                "cinematic-tech": ["cut", "cut", "dissolve", "dissolve", "iris", "slide-left"],
                "playful-tech": ["wipe", "zoom", "iris", "pixelize", "slide-right", "dissolve", "radial", "curtain", "squeeze", "swipe"]}
    cycle = families[recipe["preset"]][:]
    rng.shuffle(cycle)
    result["editing"]["transition_cycle"] = cycle
    profiles = cfg.get("voice", {}).get("profiles", [])
    if profiles:
        names = [p["name"] for p in profiles]
        recipe["voice"] = choose("voice", names)
        result["voice"]["profiles"] = [p for p in profiles if p["name"] == recipe["voice"]]
    result.setdefault("engagement", {})["humor_mode"] = recipe["humor"]
    result["creative"]["recipe"] = recipe
    return configure(result)


def look_filter(cfg):
    """FFmpeg grade + frame for this reel's recipe, or None to keep the legacy grade."""
    recipe = cfg.get("creative", {}).get("recipe") or {}
    if recipe.get("grade") not in GRADES:
        return None
    chain = GRADES[recipe["grade"]]
    frame = recipe.get("frame", "full")
    if frame == "letterbox":
        chain += ",drawbox=x=0:y=0:w=iw:h=210:c=black@1:t=fill,drawbox=x=0:y=ih-210:w=iw:h=210:c=black@1:t=fill"
    elif frame == "inset":
        accent = PALETTES[recipe.get("palette", 0) % len(PALETTES)][0].lstrip("#")
        chain += f",drawbox=x=26:y=26:w=iw-52:h=ih-52:c=0x{accent}@0.85:t=9"
    return chain


def closing_line(cfg, script=None):
    """End-card line: next-part promise for a multipart story, else this reel's rotating closer."""
    episode = (script or {}).get("episode") or {}
    if episode and episode.get("part", 1) < episode.get("total_parts", 1):
        gap = int(episode.get("gap_days", cfg.get("episodes", {}).get("gap_days", 2)))
        unit = "DAY" if gap == 1 else "DAYS"
        return f"PART {episode['part'] + 1} DROPS IN {gap} {unit} - FOLLOW SO YOU CATCH IT"
    recipe = cfg.get("creative", {}).get("recipe") or {}
    return recipe.get("closing") or cfg.get("engagement", {}).get("end_overlay", "")


def caption_options(cfg):
    """One caption recipe for automatic videos and researched storyboards."""
    options = configure(cfg)["captions"]
    return {"cap_y": options["y"], "theme": options["theme"],
            "max_words": options["max_words"], "max_chars": options["max_chars"],
            "caption_width": options["width"], "font_name": options["font_name"],
            "accent_hex": options["accent_hex"], "entrance": options["entrance"], "pattern": options["pattern"],
            "series_tag": cfg.get("content_strategy", {}).get("series_tag", ""),
            "layout": options["layout"], "casing": options["casing"],
            "headline_style": options["headline_style"], "headline_seconds": options["headline_seconds"]}


CARTOON_PROPS = ("chip", "mouse", "network", "screen", "coffee")


def cartoon_settings(cfg=None, script=None):
    cfg = configure(cfg or {})
    options = dict(cfg["cartoon"])
    prop = options.get("prop", "auto")
    if prop == "auto":
        text = " ".join(str((script or {}).get(k, "")) for k in ("topic", "title", "category")).lower()
        prop = ("coffee" if re.search(r"\b(coffee|coffeepot)\b", text) else
                "mouse" if re.search(r"\b(mouse|mice)\b", text) else
                "network" if re.search(r"\b(network|internet|web|wireless|email|messaging)\b", text) else
                "screen" if re.search(r"\b(screen|monitor|display|browser|software)\b", text) else "chip")
    if prop not in CARTOON_PROPS:
        raise ValueError(f"Unknown cartoon prop: {prop}")
    options.update(prop=prop, fullscreen=cfg.get("visuals", {}).get("fullscreen", False))
    if (script or {}).get("sentences"):
        designs = []
        poses = options.get("poses") or ["up", "point", "thumb"]
        expressions = options.get("expressions") or ["shock", "neutral", "smile", "grin"]
        for i, sentence in enumerate(script["sentences"]):
            text = str(sentence.get("text", "")).lower()
            beat_prop = ("mouse" if re.search(r"\b(mouse|mice|click)\b", text) else
                         "network" if re.search(r"\b(network|internet|web|wireless|email|signal|message)\b", text) else
                         "screen" if re.search(r"\b(screen|monitor|display|browser|software|icon)\b", text) else prop)
            beat = {"prop": beat_prop, "pose": poses[i % len(poses)],
                    "expression": expressions[i % len(expressions)], "side": "left" if i % 2 == 0 else "right"}
            beat.update(sentence.get("cartoon", {}))
            if (beat["prop"] not in CARTOON_PROPS
                    or beat["pose"] not in ("up", "point", "thumb", "hip", "hang", "wave", "temple", "cross")
                    or beat["expression"] not in ("shock", "neutral", "smile", "grin")
                    or beat["side"] not in ("left", "right")):
                raise ValueError(f"Invalid cartoon direction on sentence {i + 1}")
            designs.append(beat)
            if sentence.get("kind") == "humor" and not sentence.get("cartoon"):
                beat.update(pose="temple", expression="grin")
        options["shot_designs"] = designs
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
            "recipe": cfg.get("creative", {}).get("recipe"),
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


def style_catalog(cfg, count=1000):
    """Enumerate distinct reproducible recipes, not a list of researched facts."""
    maximum = len(presets()) * len(FONTS) * len(PALETTES) * 6 * 3
    if not isinstance(count, int) or not 1 <= count <= maximum:
        raise ValueError(f"Style count must be between 1 and {maximum}")
    recipes, seen = [], set()
    for index in range(count * 30):
        recipe = for_reel(cfg, f"catalog-{index}")["creative"]["recipe"]
        key = tuple(recipe[k] for k in ("preset", "font_name", "palette", "entrance", "pattern"))
        if key not in seen:
            seen.add(key)
            recipes.append(recipe)
        if len(recipes) == count:
            return recipes
    raise ValueError("Requested more unique styles than the configured ingredients provide")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("presets")
    catalog = commands.add_parser("catalog")
    catalog.add_argument("--count", type=int, default=1000)
    catalog.add_argument("--output", type=Path, required=True)
    create = commands.add_parser("init")
    create.add_argument("destination", type=Path)
    create.add_argument("--topic", required=True)
    create.add_argument("--preset", default="kinetic-tech")
    args = parser.parse_args()
    if args.command == "presets":
        for name, value in presets().items():
            print(f"{name}: {value['description']}")
    elif args.command == "catalog":
        from .common import load_config
        recipes = style_catalog(load_config(), args.count)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps({"count": len(recipes), "recipes": recipes}, indent=2), encoding="utf-8")
        print(f"Saved {len(recipes)} distinct style recipes to {args.output}")
    else:
        scaffold(args.destination, args.topic, args.preset)
        print(f"Created {args.destination}; add verified sources and narration, then use src.storyboard. Nothing published.")


if __name__ == "__main__":
    main()
