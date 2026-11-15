"""Tech Pop Cinema: long-form films drawn entirely in code, cut into vertical Shorts.

One continuous camera move over one drawn world (a desk of real archive prints and drawn
documents). No stock footage and no AI video: every frame is drawn on an HTML canvas by
assets/cinema/engine/cinema.js and rendered headless, then muxed with the voice, a score
and sound effects that are also synthesised in code.

python -m src.cinema bug-1947 --beats        # voice + beat table only (out/cinema/<slug>/beats.md)
python -m src.cinema bug-1947 --stills       # beat stills + camera-move strips for review (qa/)
python -m src.cinema bug-1947                # long film (16:9) + one vertical Short per part
python -m src.cinema bug-1947 --upload       # ... then upload the film and schedule the Shorts
python -m src.cinema --next --upload         # workflow: the next story that has not been posted
python -m src.cinema --list

A story lives in assets/cinema/<slug>/story.json next to its public-domain photos. Each beat is
one line of narration with ONE hero (focus) and optional cues that land on a spoken word.
"""
import argparse
import copy
import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

from . import tts
from .common import ASSETS, FONTS, OUT, ROOT, load_config, load_history, log, run, save_history

CINEMA = ASSETS / "cinema"
ENGINE = CINEMA / "engine"
FPS = 30
SR = 48000
LONG_SIZE = (2560, 1440)
SHORT_SIZE = (1080, 1920)
LEAD_IN = 0.7
BEAT_GAP = 0.42
PART_GAP = 0.95
TAIL = 4.2
SHORT_TAIL = 1.9
FONT_FILES = ("Anton-Regular.ttf", "PlayfairDisplay[wght].ttf", "PlayfairDisplay-Italic[wght].ttf",
              "Caveat[wght].ttf", "Poppins-SemiBold.ttf", "Poppins-ExtraBold.ttf")
CUE_KINDS = {"circle", "underline", "highlight", "stamp", "mark", "type", "write", "click", "thread", "spin", "notify"}


# ───────────────────────── story ─────────────────────────
def story_dir(slug):
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ValueError("Story slug must contain lowercase letters, digits and hyphens only")
    return CINEMA / slug


def load_story(slug):
    story = json.loads((story_dir(slug) / "story.json").read_text(encoding="utf-8"))
    validate(story, slug)
    return story


def validate(story, slug):
    errors = []
    items = story.get("items", {})
    for key in ("title", "beats", "items", "sources", "parts"):
        if not story.get(key):
            errors.append(f"missing {key}")
    for iid, it in items.items():
        if it.get("kind") == "photo" and not (story_dir(slug) / it["src"]).exists():
            errors.append(f"item {iid}: photo {it['src']} not found")
    for i, b in enumerate(story.get("beats", [])):
        f = b.get("focus", {})
        for iid in f.get("items", [f.get("item")]):
            if iid not in items:
                errors.append(f"beat {i}: unknown focus item {iid}")
        if f.get("rect") and isinstance(f["rect"], str) and f["rect"] not in items.get(f.get("item"), {}).get("rects", {}):
            errors.append(f"beat {i}: unknown rect {f['rect']}")
        for c in b.get("cues", []) + b.get("drop", []):
            if c.get("item") not in items:
                errors.append(f"beat {i}: cue item {c.get('item')} unknown")
            if "do" in c and c["do"] not in CUE_KINDS:
                errors.append(f"beat {i}: unknown cue {c['do']}")
            for key in ("at", "until"):
                if isinstance(c.get(key), str) and _find_word(b["text"].split(), c[key]) is None:
                    errors.append(f"beat {i}: anchor word '{c[key]}' not in line")
        if len(b["text"].split()) > 22:
            errors.append(f"beat {i}: {len(b['text'].split())} words; one idea per line, keep it under 22")
    parts = sorted({b.get("part", 0) for b in story.get("beats", [])})
    if parts != list(range(len(story.get("parts", [])))):
        errors.append("beat parts must cover every entry in parts")
    if errors:
        raise ValueError(f"{slug}: " + "; ".join(errors))


def _norm(word):
    return re.sub(r"[^\w']", "", word.lower().replace("’", "'"))


def _find_word(tokens, anchor):
    target = _norm(anchor)
    for k, tok in enumerate(tokens):
        if _norm(tok) == target:
            return k
    return None


# ───────────────────────── voice ─────────────────────────
def voice(story, work):
    cfg = copy.deepcopy(load_config())
    v = story.get("voice", {})
    cfg["voice"].update(engine="kokoro", kokoro_voice=v.get("kokoro_voice", "bm_george"),
                        speed=v.get("speed", 0.97), hook_speed_boost=1.0, clause_gap=0.08)
    lines = [b["text"] for b in story["beats"]]
    pauses = [float(b.get("pause", 0)) for b in story["beats"]]
    line_key = hashlib.sha256(json.dumps([lines, cfg["voice"]["kokoro_voice"], cfg["voice"]["speed"]]).encode()).hexdigest()[:16]
    key = hashlib.sha256(json.dumps([line_key, pauses, v.get("pitch_semitones", 0)]).encode()).hexdigest()[:16]
    cache = work / f"voice-{key}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    # the synthesised lines are cached on their own, so retiming pauses does not re-run the voice
    line_cache = work / f"lines-{line_key}.npz"
    if line_cache.exists():
        z = np.load(line_cache, allow_pickle=False)
        chunks = [z[f"a{i}"] for i in range(len(lines))]
        timings = json.loads(str(z["timings"]))
    else:
        log(f"Voice: {len(lines)} lines with {cfg['voice']['kokoro_voice']}")
        chunks, timings, _ = tts._kokoro_sentences(lines, cfg)
        np.savez(line_cache, timings=json.dumps(timings), **{f"a{i}": c for i, c in enumerate(chunks)})
    pieces, t = [np.zeros(int(LEAD_IN * tts.SR), np.float32)], LEAD_IN
    beats = []
    for i, (audio, words) in enumerate(zip(chunks, timings)):
        d = len(audio) / tts.SR
        beats.append({"a": t, "b": t + d, "words": [dict(w, start=w["start"] + t, end=w["end"] + t) for w in words]})
        pieces.append(audio)
        t += d
        nxt = story["beats"][i + 1]["part"] if i + 1 < len(lines) else None
        gap = PART_GAP if nxt is not None and nxt != story["beats"][i]["part"] else BEAT_GAP
        if nxt is None:
            gap = TAIL
        gap += pauses[i]  # a beat may ask for room to land its punchline
        pieces.append(np.zeros(int(gap * tts.SR), np.float32))
        t += gap
    audio = np.concatenate(pieces)
    audio = (audio / (np.abs(audio).max() or 1) * 0.89).astype(np.float32)
    raw = work / "voice_raw.wav"
    sf.write(raw, audio, tts.SR)
    semis = float(v.get("pitch_semitones", 0))
    out = work / f"voice-{key}.wav"
    if semis:
        ratio = 2 ** (semis / 12)
        run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-af",
             f"asetrate={int(tts.SR * ratio)},aresample={SR},atempo={1 / ratio:.6f}", "-ar", str(SR), str(out)])
    else:
        run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-ar", str(SR), str(out)])
    processed = sf.info(out).frames / SR
    scale = processed / (len(audio) / tts.SR)
    for b in beats:
        b["a"] *= scale
        b["b"] *= scale
        for w in b["words"]:
            w["start"] *= scale
            w["end"] *= scale
    result = {"wav": str(out), "duration": processed, "beats": beats}
    cache.write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result


def anchor_time(beat, timing, anchor, end=False):
    if isinstance(anchor, (int, float)):
        return timing["a"] + float(anchor)
    k = _find_word(beat["text"].split(), anchor)
    words = timing["words"]
    if k is None or k >= len(words):
        return timing["b"] if end else timing["a"]
    return words[k]["end" if end else "start"]


# ───────────────────────── spec ─────────────────────────
def build_timeline(story, vo):
    """Story + voice timings -> beats with absolute cue times, items with landing times."""
    items = copy.deepcopy(story["items"])
    beats = []
    for beat, tm in zip(story["beats"], vo["beats"]):
        cues = []
        for c in beat.get("cues", []):
            c = dict(c)
            c["t"] = anchor_time(beat, tm, c.get("at", 0))
            c["t2"] = anchor_time(beat, tm, c["until"], end=True) if c.get("until") else c["t"] + 0.6
            cues.append(c)
        for d in beat.get("drop", []):
            items[d["item"]]["land"] = anchor_time(beat, tm, d.get("at", 0)) + 0.05
        beats.append({"a": tm["a"], "b": tm["b"], "part": beat["part"], "text": beat["text"],
                      "focus": beat["focus"], "push": beat.get("push"), "cues": cues})
    # an annotation lives until the next line takes over; written/typed state persists after that
    for i, b in enumerate(beats):
        for c in b["cues"]:
            c["end"] = beats[i + 1]["a"] - 0.3 if i + 1 < len(beats) else 1e9
    return beats, items


def spec_for(story, beats, items, size, t0, duration, overlay, ending, all_beats=None):
    clean = [{k: v for k, v in b.items() if v is not None} for b in beats]
    cues = [c for b in (all_beats or beats) for c in b["cues"]]
    return {"W": size[0], "H": size[1], "fps": FPS, "t0": t0, "duration": t0 + duration,
            "frames": int(round(duration * FPS)), "world": story["world"], "desk": story.get("desk", "walnut"), "items": items,
            "beats": clean, "cues": cues, "overlay": overlay, "ending": ending}


def parts_of(beats):
    out = {}
    for b in beats:
        out.setdefault(b["part"], []).append(b)
    return [out[k] for k in sorted(out)]


def retention_notes(beats, total):
    """Review notes: every part but the last ends on an open question (each part is also posted as a
    Short, so this is the click to the next one), and the film reopens a loop at least every 90 s."""
    from . import shorts_playbook
    notes = []
    parts = parts_of(beats)
    for p, pb in enumerate(parts[:-1]):
        if not shorts_playbook.ending_is_cliffhanger([b["text"] for b in pb]):
            notes.append(f"part {p + 1} ends resolved; close it on a question that part {p + 2} answers")
    for g in shorts_playbook.open_loop_gaps([(b["a"], b["text"]) for b in beats], total):
        notes.append(f"no new question or turn from {g['from']:.0f}s to {g['to']:.0f}s ({g['seconds']:.0f}s); "
                     "add a source-backed 'but' or question in that stretch")
    return notes


def short_window(part_beats):
    t0 = max(0.0, part_beats[0]["a"] - 0.45)
    t1 = part_beats[-1]["b"] + SHORT_TAIL
    return t0, t1 - t0


# ───────────────────────── frames ─────────────────────────
def node_env():
    import os
    env = os.environ.copy()
    for module in (ROOT / "node_modules/playwright/index.mjs",
                   Path(env.get("APPDATA", "")) / "npm/node_modules/playwright/index.mjs"):
        if module.exists():
            env["PLAYWRIGHT_MODULE"] = module.resolve().as_uri()
            break
    return env


def prepare_web(spec, slug, work, name):
    web = work / f"web-{name}"
    (web / "fonts").mkdir(parents=True, exist_ok=True)
    (web / "media").mkdir(exist_ok=True)
    for f in ("index.html", "cinema.js"):
        shutil.copy2(ENGINE / f, web / f)
    for f in FONT_FILES:
        shutil.copy2(FONTS / f, web / "fonts" / f)
    for it in spec["items"].values():
        if it.get("kind") == "photo":
            shutil.copy2(story_dir(slug) / it["src"], web / "media" / it["src"])
    (web / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
    return web


def draw(web, out_dir, selection, workers=6):
    out_dir.mkdir(parents=True, exist_ok=True)
    # reuse a finished frame set when the spec that drew it has not changed
    stamp = out_dir / "spec.sha"
    digest = hashlib.sha256((web / "spec.json").read_bytes() + (web / "cinema.js").read_bytes() + selection.encode()).hexdigest()
    m = re.fullmatch(r"0-(\d+)", selection)
    if m and stamp.exists() and stamp.read_text() == digest and len(list(out_dir.glob("f*.jpg"))) == int(m.group(1)) + 1:
        log(f"Frames up to date in {out_dir.name}")
        return out_dir
    node = shutil.which("node") or "node"
    r = subprocess.run([node, str(ENGINE / "render.mjs"), str(web.resolve()), str(out_dir.resolve()), selection, str(workers)],
                       env=node_env(), cwd=ROOT)
    if r.returncode:
        raise RuntimeError("Cinema rendering failed; check Node, Playwright and Chromium")
    if m:
        stamp.write_text(digest)
    return out_dir


def camera_track(web, frames, work):
    """Camera position for every frame (for whoosh sound effects and the smoothness check)."""
    script = work / "camera.mjs"
    script.write_text(
        "import http from 'node:http';import fs from 'node:fs';import path from 'node:path';"
        "const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||'playwright');"
        "const [,,root,out,n]=process.argv;"
        "const mime={'.js':'text/javascript','.json':'application/json','.html':'text/html','.jpg':'image/jpeg','.ttf':'font/ttf'};"
        "const srv=http.createServer((q,s)=>{const p=path.join(root,decodeURIComponent(new URL(q.url,'http://x').pathname));"
        "if(!fs.existsSync(p)){s.writeHead(404);s.end();return;}s.writeHead(200,{'Content-Type':mime[path.extname(p)]||'application/octet-stream'});fs.createReadStream(p).pipe(s);});"
        "await new Promise(r=>srv.listen(0,'127.0.0.1',r));const b=await chromium.launch();const pg=await b.newPage();"
        "await pg.goto(`http://127.0.0.1:${srv.address().port}/index.html`);await pg.waitForFunction(()=>window.ready||window.err);"
        "const e=await pg.evaluate(()=>window.err);if(e)throw new Error(e);"
        "const track=await pg.evaluate(n=>{const S=[];"
        "for(let f=0;f<n;f++){const c=window.cameraAt(window.__t0+f/30);S.push([c.x,c.y,c.lz,c.r]);}return S;},+n);"
        "fs.writeFileSync(out,JSON.stringify(track));await b.close();srv.close();", encoding="utf-8")
    out = work / f"camera-{web.name}.json"
    r = subprocess.run([shutil.which("node") or "node", str(script), str(web.resolve()), str(out), str(frames)], env=node_env(), cwd=ROOT)
    if r.returncode:
        raise RuntimeError("camera track failed")
    return np.array(json.loads(out.read_text()))


def motion_report(track, size):
    """Screen-space speed per frame; flags dead stops and jerks (acceleration spikes)."""
    base = min(size) / 1080
    z = np.exp(track[:, 2]) * base
    v = np.hypot(np.diff(track[:, 0]), np.diff(track[:, 1])) * z[1:] + np.abs(np.diff(track[:, 2])) * np.hypot(*size) * 0.5
    a = np.diff(v)
    jerks = [int(i) for i in np.where(np.abs(a) > max(6.0, np.percentile(np.abs(a), 99.5) * 1.5))[0]]
    stops = int(np.sum(v < 0.02))
    return {"max_px_per_frame": round(float(v.max()), 1), "median_px_per_frame": round(float(np.median(v)), 2),
            "dead_stop_frames": stops, "max_accel": round(float(np.abs(a).max()), 2), "jerk_frames": jerks[:20]}, v


# ───────────────────────── sound (all synthesised) ─────────────────────────
def _sos(kind, f, order=2):
    return butter(order, f, btype=kind, fs=SR, output="sos")


def _env(n, attack, decay):
    t = np.arange(n) / SR
    return np.minimum(1, t / max(attack, 1e-4)) * np.exp(-t / decay)


def _place(buf, t, sig, gain=1.0):
    i = int(t * SR)
    if i < 0:
        sig, i = sig[-i:], 0
    j = min(len(buf), i + len(sig))
    if j > i:
        buf[i:j] += sig[: j - i] * gain


def sfx_track(beats, items, duration, speeds, t0, rng):
    buf = np.zeros(int((duration + 1) * SR))
    noise = lambda n: rng.standard_normal(n)
    def thud(f0=70, dur=0.25):
        n = int(dur * SR); t = np.arange(n) / SR
        body = np.sin(2 * np.pi * f0 * t * (1 - 0.3 * t)) * _env(n, 0.002, 0.07)
        rustle = sosfilt(_sos("bandpass", [300, 3200]), noise(n)) * _env(n, 0.001, 0.05)
        return body * 0.9 + rustle * 0.6
    def scratch(dur, lo=1800, hi=7000, rate=13):
        n = int(dur * SR); t = np.arange(n) / SR
        s = sosfilt(_sos("bandpass", [lo, hi]), noise(n)) * (0.55 + 0.45 * np.sin(2 * np.pi * rate * t) ** 2)
        return s * np.minimum(1, t / 0.03) * np.minimum(1, (dur - t) / 0.08)
    def click(f=3200):
        n = int(0.06 * SR); t = np.arange(n) / SR
        return (sosfilt(_sos("highpass", 2500), noise(n)) * _env(n, 0.0003, 0.006) + np.sin(2 * np.pi * f * t) * _env(n, 0.0005, 0.015) * 0.5)
    def chime():
        n = int(1.2 * SR); t = np.arange(n) / SR
        return (np.sin(2 * np.pi * 880 * t) + 0.6 * np.sin(2 * np.pi * 1320 * t + 0.5) * (t > 0.09)) * _env(n, 0.004, 0.35) * 0.4
    for it in items.values():
        land = it.get("land")
        if land is not None and t0 - 0.5 < land < t0 + duration:
            _place(buf, land - t0, thud(62 if it.get("kind") == "photo" else 80), 0.5)
    for b in beats:
        for c in b["cues"]:
            t = c["t"] - t0
            if not (-0.5 < t < duration):
                continue
            kind = c["do"]
            if kind == "circle":
                _place(buf, t - 0.1, scratch(0.55), 0.09)
            elif kind == "underline":
                _place(buf, t, scratch(max(0.4, c["t2"] - c["t"]), 1500, 6000, 9), 0.08)
            elif kind == "highlight":
                _place(buf, t, scratch(max(0.4, c["t2"] - c["t"]), 900, 3500, 5), 0.06)
            elif kind == "stamp":
                _place(buf, t + 0.12, thud(48, 0.4), 0.9)
                _place(buf, t + 0.12, click(900), 0.4)
            elif kind == "type":
                n = len(items[c["item"]].get("text", "")) or 10
                for k in range(n):
                    _place(buf, t + 0.1 + k * (c["t2"] - c["t"]) / n, click(2400 + rng.integers(-300, 300)), 0.22)
            elif kind == "click":
                _place(buf, t, click(3600), 0.5)
            elif kind == "notify":
                _place(buf, t, chime(), 0.5)
            elif kind == "spin":
                for k in range(8):
                    _place(buf, t + k * 0.2, click(1800), 0.12)
            elif kind in ("write", "mark"):
                _place(buf, t, scratch(0.5, 1200, 5000, 7), 0.07)
    # whooshes follow the camera speed
    if speeds is not None and len(speeds):
        env = np.interp(np.arange(len(buf)) / SR * FPS, np.arange(len(speeds)), speeds)
        env = np.clip((env - 6) / 60, 0, 1) ** 1.3
        air = sosfilt(_sos("bandpass", [250, 2500]), noise(len(buf)))
        buf += air * env * 0.12
    return buf


def score(duration, beats, t0, rng):
    """Slow documentary bed: a drone, felt-piano motif and a soft pulse, swelling at part turns."""
    n = int((duration + 1) * SR)
    t = np.arange(n) / SR
    root = 146.83  # D3
    chords = [[0, 3, 7], [-4, 0, 3], [-2, 2, 5], [-5, -1, 2]]  # Dm, Bb, C, A-ish
    bar = 60 / 66 * 4
    out = np.zeros(n)
    # drone
    for k, mult in enumerate((0.5, 1.0, 1.5)):
        out += np.sin(2 * np.pi * root * mult * t + k) * (0.05 / (k + 1)) * (0.8 + 0.2 * np.sin(2 * np.pi * 0.05 * t + k))
    pad = np.zeros(n)
    for ci in range(int(duration / bar) + 2):
        ch = chords[ci % len(chords)]
        s, e = int(ci * bar * SR), int((ci + 1) * bar * SR + 0.8 * SR)
        seg = np.arange(max(0, min(n, e) - s)) / SR
        if len(seg) == 0:
            continue
        env = np.minimum(1, seg / 1.2) * np.minimum(1, (len(seg) / SR - seg) / 1.0)
        for semi in ch:
            f = root * 2 ** (semi / 12)
            pad[s:s + len(seg)] += (np.sin(2 * np.pi * f * seg) + 0.3 * np.sin(2 * np.pi * f * 2.003 * seg)) * env * 0.035
        # felt piano: an arpeggio of the chord, one note every half bar
        for k, semi in enumerate(ch + [ch[0] + 12]):
            nt = ci * bar + k * bar / 4
            m = int(2.5 * SR); tt = np.arange(m) / SR
            f = root * 2 * 2 ** (semi / 12)
            note = (np.sin(2 * np.pi * f * tt) + 0.25 * np.sin(4 * np.pi * f * tt) + 0.08 * np.sin(6 * np.pi * f * tt)) * _env(m, 0.006, 0.7)
            _place(out, nt, note, 0.05 * (0.7 + 0.3 * rng.random()))
    out += sosfilt(_sos("lowpass", 1800), pad)
    # pulse: soft low heartbeat
    for k in range(int(duration / (bar / 2))):
        m = int(0.3 * SR); tt = np.arange(m) / SR
        _place(out, k * bar / 2, np.sin(2 * np.pi * 55 * tt) * _env(m, 0.005, 0.09), 0.10)
    # swell into each part turn
    for i in range(1, len(beats)):
        if beats[i]["part"] != beats[i - 1]["part"]:
            tt = beats[i]["a"] - t0
            m = int(2.0 * SR); x = np.arange(m) / SR
            riser = sosfilt(_sos("bandpass", [400, 4000]), rng.standard_normal(m)) * (x / 2.0) ** 2
            _place(out, tt - 2.0, riser, 0.05)
            hit = np.sin(2 * np.pi * 41 * x) * _env(m, 0.003, 0.5)
            _place(out, tt - 0.05, hit, 0.25)
    out = sosfilt(_sos("highpass", 30), out)
    fade = int(2.0 * SR)
    out[:int(1.0 * SR)] *= np.linspace(0, 1, int(1.0 * SR))
    end = int(duration * SR)
    out[max(0, end - fade):end] *= np.linspace(1, 0, min(fade, end))
    out[end:] = 0
    return out


def mix(vo_wav, beats, items, t0, duration, speeds, work, name):
    rng = np.random.default_rng(int(hashlib.sha256(name.encode()).hexdigest()[:8], 16))
    voice, sr = sf.read(vo_wav, dtype="float32")
    voice = voice[int(t0 * SR): int((t0 + duration) * SR)]
    n = int(duration * SR)
    voice = np.pad(voice, (0, max(0, n - len(voice))))[:n]
    fx = sfx_track(beats, items, duration, speeds, t0, rng)[:n]
    # music runs on the full film clock so a Short slice matches the film
    bed_full = score(t0 + duration, beats, 0.0, np.random.default_rng(7))
    bed = bed_full[int(t0 * SR): int(t0 * SR) + n]
    bed = np.pad(bed, (0, max(0, n - len(bed))))
    # duck the bed under the voice
    # 250 ms moving average via cumulative sum (a direct convolution is O(n*k) and stalls)
    k = int(0.25 * SR)
    c = np.concatenate([[0.0], np.cumsum(np.abs(voice), dtype=np.float64)])
    idx = np.arange(n)
    lo, hi = np.clip(idx - k // 2, 0, n), np.clip(idx + k // 2, 0, n)
    env = (c[hi] - c[lo]) / np.maximum(1, hi - lo)
    duck = 1 - 0.55 * np.clip(env / 0.05, 0, 1)
    fi = int(0.12 * SR)
    bed[:fi] *= np.linspace(0, 1, fi)
    st = voice * 1.0 + bed * duck * 1.25 + fx
    st[-int(0.4 * SR):] *= np.linspace(1, 0, int(0.4 * SR))
    raw = work / f"mix-{name}.wav"
    sf.write(raw, (st / max(1.0, np.abs(st).max() / 0.95)).astype(np.float32), SR)
    final = work / f"mix-{name}-norm.wav"
    run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", str(SR), "-ac", "2", str(final)])
    return final


def encode(frames_dir, audio, out_path, size):
    run(["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-i", str(frames_dir / "f%05d.jpg"), "-i", str(audio),
         "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-tune", "grain", "-maxrate", "28M", "-bufsize", "56M",
         # canvas JPEGs are full-range BT.601; deliver TV-range BT.709 so YouTube shows true blacks
         "-vf", "scale=in_range=pc:out_range=tv:in_color_matrix=bt601:out_color_matrix=bt709,format=yuv420p",
         "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
         "-profile:v", "high", "-movflags", "+faststart", "-c:a", "aac", "-b:a", "320k", "-shortest", str(out_path)])
    return out_path


# ───────────────────────── review artefacts ─────────────────────────
def beat_table(story, beats, path):
    rows = ["| # | time | narration | hero on screen | on-screen text / cue |", "|---|---|---|---|---|"]
    for i, b in enumerate(beats):
        f = b["focus"]
        hero = "+".join(f.get("items", [f.get("item")])) + (f"/{f['rect']}" if f.get("rect") else "")
        cues = ", ".join(f"{c['do']}@{c['t']:.2f}s" + (f" '{c.get('text')}'" if c.get("text") else "") for c in b["cues"]) or "-"
        mins, secs = divmod(b["a"], 60)
        rows.append(f"| {i + 1} | {int(mins)}:{secs:05.2f} | {b['text']} | {hero} | {cues} |")
    path.write_text(f"# Beat table: {story['title']}\n\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return path


def contact_sheet(paths, out, cols, labels=None, thumb_w=640):
    from PIL import Image, ImageDraw, ImageFont
    ims = [Image.open(p) for p in paths]
    w = thumb_w
    h = int(w * ims[0].height / ims[0].width)
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * w, rows * (h + 34)), (12, 12, 12))
    font = ImageFont.truetype(str(FONTS / "Poppins-SemiBold.ttf"), 20)
    d = ImageDraw.Draw(sheet)
    for k, im in enumerate(ims):
        x, y = (k % cols) * w, (k // cols) * (h + 34)
        sheet.paste(im.resize((w, h)), (x, y + 34))
        if labels:
            d.text((x + 8, y + 4), labels[k][:60], fill=(230, 230, 230), font=font)
    sheet.save(out, quality=88)
    return out


# ───────────────────────── upload ─────────────────────────
def chapters(beats, story):
    lines, seen = [], set()
    for b in beats:
        if b["part"] not in seen:
            seen.add(b["part"])
            t = 0 if not lines else int(b["a"] - 0.3)
            lines.append(f"{t // 60}:{t % 60:02d} {story['parts'][b['part']]}")
    return lines


def metadata(story, beats, cfg, kind, part=None, film_url=None):
    handle = cfg["channel"]["handle"]
    src = [f"{s['name']}: {s['url']}" for s in story["sources"]]
    tail = ["", "Sources:", *src, "", "Photo credits:", *story["credits"], "",
            "Every frame is drawn in code from real archive photos. Narration uses an AI-generated voice.",
            f"Subscribe for the hidden history of everyday tech. {handle}"]
    tags = list(dict.fromkeys(story.get("tags", []) + ["tech history", "computer history"]))
    if kind == "film":
        desc = [story["description"], "", *chapters(beats, story), *tail, "", " ".join(story.get("hashtags", []))]
        return {"title": story["title"][:100], "description": "\n".join(desc)[:4900], "tags": tags}
    n = len(story["parts"])
    head = [f"Part {part + 1} of {n}: {story['parts'][part]}."]
    if film_url:
        head.append(f"Full film: {film_url}")
    desc = head + ["", story["description"], *tail, "", " ".join(["#shorts"] + story.get("hashtags", [])[:2])]
    title = story["short_titles"][part] if part < len(story.get("short_titles", [])) else f"{story['title']} (Part {part + 1})"
    return {"title": f"{title} | Part {part + 1}/{n}"[:100], "description": "\n".join(desc)[:4900], "tags": tags + ["shorts"]}


def upload_all(slug, story, beats, outputs, cfg):
    from . import upload
    if not upload.credentials_present():
        raise RuntimeError("YouTube credentials missing (YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN)")
    hist = load_history()
    records = hist.setdefault("cinema", [])
    record = next((r for r in records if r["slug"] == slug), None)
    if record is None:
        record = {"slug": slug, "title": story["title"], "date": dt.date.today().isoformat(), "shorts": []}
        records.append(record)
    if record.get("pending_upload"):
        raise RuntimeError(f"Uncertain cinema upload ({record['pending_upload']}); reconcile its YouTube ID in history before retrying")

    def publish(path, meta, target):
        # Persist intent before the external write. A timeout may still have published.
        record["pending_upload"] = target
        save_history(hist)
        return upload.upload_video(path, meta, cfg)

    meta = metadata(story, beats, cfg, "film")
    if not record.get("film_id"):
        log(f"Uploading film: {meta['title']}")
        record["film_id"] = publish(outputs["film"], meta, "film")
        record.pop("pending_upload", None)
        save_history(hist)
    film_id = record["film_id"]
    film_url = f"https://youtu.be/{film_id}"
    log(f"  film live: {film_url}")
    try:
        upload.set_thumbnail(film_id, outputs["thumb"])
    except Exception as e:  # noqa: BLE001
        log(f"  custom thumbnail skipped: {e}")
    now = dt.datetime.now(dt.timezone.utc)
    for p, path in enumerate(outputs["shorts"]):
        if any(s["part"] == p + 1 and s.get("id") for s in record["shorts"]):
            continue
        m = metadata(story, beats, cfg, "short", p, film_url)
        if p:
            # one part per day at the evening slot, so the parts do not crowd each other
            when = (now + dt.timedelta(days=p)).replace(hour=14, minute=37, second=0, microsecond=0)
            m["publish_at"] = when.isoformat().replace("+00:00", "Z")
        vid = publish(path, m, f"short{p + 1}")
        record["shorts"].append({"part": p + 1, "id": vid, "publish_at": m.get("publish_at")})
        record.pop("pending_upload", None)
        save_history(hist)
        log(f"  short {p + 1}: https://youtube.com/shorts/{vid}" + (f" (scheduled {m['publish_at']})" if m.get("publish_at") else ""))
    record["complete"] = True
    save_history(hist)
    return record


# ───────────────────────── main ─────────────────────────
def produce(slug, stills=False, beats_only=False, do_upload=False, workers=6, only=None):
    story = load_story(slug)
    out = OUT / "cinema" / slug
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
    vo = voice(story, work)
    beats, items = build_timeline(story, vo)
    beat_table(story, beats, out / "beats.md")
    log(f"Beat table: {out / 'beats.md'} ({vo['duration']:.1f}s)")
    retention = retention_notes(beats, vo["duration"])
    for note in retention:
        log(f"  retention tip: {note}")
    if retention:
        with open(out / "beats.md", "a", encoding="utf-8") as f:
            f.write("\n## Retention notes\n\n" + "\n".join(f"- {n}" for n in retention) + "\n")
    if beats_only:
        return
    total = vo["duration"]
    film_overlay = {"end": story.get("end_title", story["title"]).upper(), "endSmall": "TECH POP DAILY",
                    "endFrom": beats[-1]["b"] + 1.0}
    film_spec = spec_for(story, beats, items, LONG_SIZE, 0.0, total, film_overlay, "overview")
    parts = parts_of(beats)
    short_specs = []
    for p, pb in enumerate(parts):
        t0, dur = short_window(pb)
        end = f"PART {p + 2} IS NEXT" if p < len(parts) - 1 else "WATCH THE FULL FILM ON THE CHANNEL"
        ov = {"label": f"PART {p + 1} OF {len(parts)}", "labelUntil": t0 + 2.6, "end": end, "endFrom": pb[-1]["b"] + 0.15}
        short_specs.append((p, pb, t0, dur, spec_for(story, pb, items, SHORT_SIZE, t0, dur, ov, "hold", beats)))
    qa = out / "qa"
    qa.mkdir(exist_ok=True)
    if stills:
        review_stills(slug, story, film_spec, short_specs, work, qa, workers)
        return
    outputs = {"shorts": []}
    if only in (None, "film"):
        web = prepare_web(film_spec, slug, work, "film")
        track = camera_track(web, film_spec["frames"], work)
        rep, speeds = motion_report(track, LONG_SIZE)
        log(f"Film motion: {rep}")
        frames = draw(web, work / "frames-film", f"0-{film_spec['frames'] - 1}", workers)
        audio = mix(vo["wav"], beats, items, 0.0, total, speeds, work, "film")
        outputs["film"] = encode(frames, audio, out / f"{slug}-film.mp4", LONG_SIZE)
        stamp = next((c["t"] for b in beats for c in b["cues"] if c["do"] == "stamp"), beats[0]["b"])
        outputs["thumb"] = thumbnail(frames / f"f{int((stamp + 0.6) * FPS):05d}.jpg", out / "thumbnail.jpg")
        log(f"Film: {outputs['film']}")
    for p, pb, t0, dur, spec in short_specs:
        if only not in (None, "shorts", f"short{p + 1}"):
            continue
        web = prepare_web(spec, slug, work, f"short{p + 1}")
        track = camera_track(web, spec["frames"], work)
        rep, speeds = motion_report(track, SHORT_SIZE)
        log(f"Short {p + 1} motion: {rep}")
        frames = draw(web, work / f"frames-short{p + 1}", f"0-{spec['frames'] - 1}", workers)
        audio = mix(vo["wav"], pb, items, t0, dur, speeds, work, f"short{p + 1}")
        path = encode(frames, audio, out / f"{slug}-short{p + 1}.mp4", SHORT_SIZE)
        outputs["shorts"].append(path)
        log(f"Short {p + 1}: {path} ({dur:.1f}s)")
    cfg = load_config()
    meta = {"film": metadata(story, beats, cfg, "film"),
            "shorts": [metadata(story, beats, cfg, "short", p) for p in range(len(parts))]}
    (out / "metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    if do_upload:
        if only is not None:
            raise RuntimeError("--upload needs the full set; drop --only")
        rec = upload_all(slug, story, beats, outputs, cfg)
        (out / "posted.json").write_text(json.dumps(rec, indent=2), encoding="utf-8")
    return outputs


def thumbnail(frame, out):
    from PIL import Image
    im = Image.open(frame).convert("RGB").resize((1280, 720), Image.LANCZOS)
    im.save(out, quality=92)
    return out


def review_stills(slug, story, film_spec, short_specs, work, qa, workers):
    """Stills from every beat (film and Shorts) plus 8-frame strips of every camera move."""
    marks, labels = [], []
    for i, b in enumerate(film_spec["beats"]):
        marks.append(int((b["a"] + 0.72 * (b["b"] - b["a"])) * FPS))
        labels.append(f"{i + 1}. {b['text']}")
    marks.append(film_spec["frames"] - 8)
    labels.append("end")
    web = prepare_web(film_spec, slug, work, "film")
    d = draw(web, work / "stills-film", ",".join(map(str, marks)), workers)
    contact_sheet([d / f"f{m:05d}.jpg" for m in marks], qa / "film-beats.jpg", 4, labels)
    # camera moves: frames between consecutive beats
    seq, sl = [], []
    for i in range(1, len(film_spec["beats"])):
        a, b = film_spec["beats"][i - 1]["b"], film_spec["beats"][i]["a"] + 0.9
        for k in range(8):
            seq.append(int((a - 0.6 + k * (b - a + 0.6) / 7) * FPS))
            sl.append(f"move {i}->{i + 1} #{k}")
    d2 = draw(web, work / "stills-moves", ",".join(map(str, sorted(set(seq)))), workers)
    for start in range(0, len(seq), 8 * 7):
        chunk = seq[start:start + 56]
        contact_sheet([d2 / f"f{m:05d}.jpg" for m in chunk], qa / f"film-moves-{start // 56 + 1}.jpg", 8, sl[start:start + 56], 320)
    for p, pb, t0, dur, spec in short_specs:
        web = prepare_web(spec, slug, work, f"short{p + 1}")
        ms = [0] + [int((b["a"] + 0.72 * (b["b"] - b["a"]) - t0) * FPS) for b in pb] + [spec["frames"] - 4]
        d3 = draw(web, work / f"stills-short{p + 1}", ",".join(map(str, ms)), workers)
        contact_sheet([d3 / f"f{m:05d}.jpg" for m in ms], qa / f"short{p + 1}-beats.jpg", 5,
                      ["first frame"] + [b["text"] for b in pb] + ["end"], 360)
    log(f"Review sheets in {qa}")


def next_story():
    posted = {r["slug"] for r in load_history().get("cinema", []) if r.get("complete")}
    for d in sorted(CINEMA.iterdir()):
        if (d / "story.json").exists() and d.name not in posted:
            return d.name
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("slug", nargs="?")
    ap.add_argument("--next", action="store_true", help="pick the next story not yet posted")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--beats", action="store_true", help="voice + beat table only")
    ap.add_argument("--stills", action="store_true", help="review sheets only")
    ap.add_argument("--upload", action="store_true", help="upload the film and schedule the Shorts")
    ap.add_argument("--only", help="film | shorts | short1 | short2 ...")
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    if a.list:
        posted = {r["slug"] for r in load_history().get("cinema", [])}
        for d in sorted(CINEMA.iterdir()):
            if (d / "story.json").exists():
                print(f"{d.name:24} {'posted' if d.name in posted else 'ready'}")
        return
    slug = next_story() if a.next else a.slug
    if not slug:
        log("No unposted cinema story; add one under assets/cinema/<slug>/story.json")
        return
    produce(slug, stills=a.stills, beats_only=a.beats, do_upload=a.upload, workers=a.workers, only=a.only)


if __name__ == "__main__":
    main()
