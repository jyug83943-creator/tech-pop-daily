"""Render the supplied cartoon kit as a transparent animated companion to real footage.

python -m src.cartoon out/work_apollo-brag-preview --stills
python -m src.cartoon out/work_apollo-brag-preview
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

from .common import ASSETS, ROOT, log, run
from .creative import cartoon_settings, configure

KIT = ASSETS / "cartoon-kit"


def source_signature():
    digest = hashlib.sha256()
    for name in ("tech/main.js", "tech/index.html", "tech/render.mjs", "engine/motion.js",
                 "engine/roman.js", "engine/paint.js", "runtime/lib/toon.ts", "runtime/lib/three.module.js"):
        digest.update((KIT / name).read_bytes())
    return digest.hexdigest()


def frame_spec(voice, total, options=None):
    boundaries = [0] + [max(0, round((s["start"] - 0.06) * 30)) for s in voice["sentences"][1:]]
    import math
    end = math.ceil(total * 30)
    if not voice["sentences"] or any(b <= a for a, b in zip(boundaries, boundaries[1:])) or end <= boundaries[-1]:
        raise ValueError("Cartoon timing must fit the narration")
    options = options if options is not None else cartoon_settings()
    designs = options.get("shot_designs", [])
    if designs and len(designs) != len(boundaries):
        raise ValueError("Every cartoon shot needs a design matching the picture cuts")
    return {"frames": end, "fps": 30, "cartoon": options if options is not None else cartoon_settings(),
            "shots": [dict(a=a, b=b, **(designs[i] if designs else {}))
                      for i, (a, b) in enumerate(zip(boundaries, boundaries[1:] + [end]))]}


def prepare(voice, total, work, options=None):
    web = Path(work) / "cartoon_web"
    web.mkdir(parents=True, exist_ok=True)
    (web / "lib").mkdir(exist_ok=True)
    for name in ("index.html", "main.js"):
        shutil.copy2(KIT / "tech" / name, web / name)
    for name in ("motion.js", "paint.js"):
        shutil.copy2(KIT / "engine" / name, web / name)
    shutil.copy2(KIT / "runtime/lib/three.module.js", web / "lib/three.module.js")
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node 22.6+ is required for the cartoon kit")
    strip = ("const fs=require('node:fs'),m=require('node:module');"
             "fs.writeFileSync(process.argv[2],m.stripTypeScriptTypes(fs.readFileSync(process.argv[1],'utf8'),{mode:'transform'})"
             "+'\\n'+fs.readFileSync(process.argv[3],'utf8'));")
    run([node, "-e", strip, str(KIT / "runtime/lib/toon.ts"), str(web / "toon.js"), str(KIT / "engine/roman.js")])
    spec = frame_spec(voice, total, options)
    (web / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
    return web, spec


def _environment():
    env = os.environ.copy()
    local = ROOT / "node_modules/playwright/index.mjs"
    global_module = Path(env.get("APPDATA", "")) / "npm/node_modules/playwright/index.mjs"
    module = local if local.exists() else global_module
    if module.exists():
        env["PLAYWRIGHT_MODULE"] = module.resolve().as_uri()
    return env


def render(voice, total, work, stills_only=False, options=None):
    overlay = Path(work) / "cartoon-overlay.mov"
    cached_spec = Path(work) / "cartoon_web/spec.json"
    cached_engine = Path(work) / "cartoon_web/main.js"
    cache_file = Path(work) / "cartoon-cache.json"
    try:
        cache = json.loads(cache_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    signature = source_signature()
    if (not stills_only and overlay.exists() and cached_spec.exists() and cached_engine.exists()
            and json.loads(cached_spec.read_text(encoding="utf-8")) == frame_spec(voice, total, options)
            and cached_engine.read_bytes() == (KIT / "tech/main.js").read_bytes()
            and cache.get("source_signature") == signature
            and cache.get("frame_spec") == frame_spec(voice, total, options)):
        log("Using the matching rendered cartoon animation")
        return overlay
    web, spec = prepare(voice, total, work, options)
    frames = Path(work) / ("cartoon_stills" if stills_only else "cartoon_frames")
    frames.mkdir(exist_ok=True)
    if stills_only:
        selected = [min(spec["frames"] - 1, (s["a"] + s["b"]) // 2) for s in spec["shots"]]
        selection = ",".join(map(str, selected))
    else:
        selection = f"0-{spec['frames'] - 1}"
    log("Drawing cartoon characters, gestures and the animated device…")
    result = subprocess.run([shutil.which("node") or "node", str(KIT / "tech/render.mjs"),
                             str(web.resolve()), str(frames.resolve()), selection], env=_environment(), cwd=ROOT)
    if result.returncode:
        raise RuntimeError("Cartoon rendering failed; check Node, Playwright and Chromium")
    if stills_only:
        from PIL import Image
        sheet = Image.new("RGB", (270 * min(3, len(selected)), 480 * ((len(selected) + 2) // 3)), "#14243c")
        for i, f in enumerate(selected):
            with Image.open(frames / f"f{f:04d}.png") as image:
                image = image.resize((270, 480))
                sheet.paste(image, ((i % 3) * 270, (i // 3) * 480), image)
        target = Path(work) / "cartoon-look.jpg"
        sheet.save(target, quality=92)
        return target
    run(["ffmpeg", "-y", "-v", "error", "-framerate", "30", "-i", str(frames / "f%04d.png"),
         "-frames:v", str(spec["frames"]), "-c:v", "qtrle", "-pix_fmt", "argb", str(overlay)])
    pending = cache_file.with_suffix(".tmp")
    pending.write_text(json.dumps({"source_signature": signature, "frame_spec": spec}), encoding="utf-8")
    pending.replace(cache_file)
    return overlay


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--stills", action="store_true")
    parser.add_argument("--preset", choices=("kinetic-tech", "cinematic-tech", "playful-tech"))
    parser.add_argument("--prop", choices=("auto", "chip", "mouse", "network", "screen", "coffee"))
    parser.add_argument("--topic", default="")
    args = parser.parse_args()
    voice = json.loads((args.work / "voice_timings.json").read_text(encoding="utf-8"))
    from .common import load_config
    cfg = load_config()
    if args.preset:
        cfg.setdefault("creative", {})["preset"] = args.preset
    if args.prop:
        cfg.setdefault("cartoon", {})["prop"] = args.prop
    options = cartoon_settings(configure(cfg), {"topic": args.topic})
    log(str(render(voice, voice["duration"] + 0.3, args.work, args.stills, options)))


if __name__ == "__main__":
    main()
