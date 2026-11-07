"""Render the supplied cartoon kit as a transparent animated companion to real footage.

python -m src.cartoon out/work_apollo-brag-preview --stills
python -m src.cartoon out/work_apollo-brag-preview
"""
import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

from .common import ASSETS, ROOT, log, run

KIT = ASSETS / "cartoon-kit"


def frame_spec(voice, total):
    boundaries = [0] + [max(0, round((s["start"] - 0.06) * 30)) for s in voice["sentences"][1:]]
    end = round(total * 30)
    if not boundaries or end <= boundaries[-1]:
        raise ValueError("Cartoon timing must fit the narration")
    return {"frames": end, "fps": 30,
            "shots": [{"a": a, "b": b} for a, b in zip(boundaries, boundaries[1:] + [end])]}


def prepare(voice, total, work):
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
    spec = frame_spec(voice, total)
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


def render(voice, total, work, stills_only=False):
    web, spec = prepare(voice, total, work)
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
        from PIL import Image, ImageDraw
        sheet = Image.new("RGB", (270 * min(3, len(selected)), 480 * ((len(selected) + 2) // 3)), "#14243c")
        for i, f in enumerate(selected):
            with Image.open(frames / f"f{f:04d}.png") as image:
                image = image.resize((270, 480))
                sheet.paste(image, ((i % 3) * 270, (i // 3) * 480), image)
        target = Path(work) / "cartoon-look.jpg"
        sheet.save(target, quality=92)
        return target
    overlay = Path(work) / "cartoon-overlay.mov"
    run(["ffmpeg", "-y", "-v", "error", "-framerate", "30", "-i", str(frames / "f%04d.png"),
         "-frames:v", str(spec["frames"]), "-c:v", "qtrle", "-pix_fmt", "argb", str(overlay)])
    return overlay


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--stills", action="store_true")
    args = parser.parse_args()
    voice = json.loads((args.work / "voice_timings.json").read_text(encoding="utf-8"))
    log(str(render(voice, voice["duration"] + 0.3, args.work, args.stills)))


if __name__ == "__main__":
    main()
