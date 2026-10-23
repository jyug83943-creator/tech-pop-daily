"""Finds a visual for every sentence.

Priority per scene:
  1. Pexels portrait stock video (free API key, free licence, no attribution required)
  2. Images from the Wikipedia article (shown with a blurred backdrop + slow zoom)
  3. Animated brand gradient with a big emoji (always works, even offline)
"""
import os
import random

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from .common import log, user_agent

PEXELS_SEARCH = "https://api.pexels.com/videos/search"
WIKI_API = "https://en.wikipedia.org/w/api.php"
W, H = 1080, 1920


def _download(url, path, headers=None, max_mb=80):
    with requests.get(url, stream=True, timeout=60, headers=headers or {}) as r:
        r.raise_for_status()
        size = 0
        with open(path, "wb") as f:
            for chunk in r.iter_content(1 << 16):
                size += len(chunk)
                if size > max_mb * 1024 * 1024:
                    raise RuntimeError("file too large")
                f.write(chunk)
    return path


# ───────────────────────── Pexels ─────────────────────────
def _best_file(video):
    files = [f for f in video.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("width") and f.get("height")]
    portrait = [f for f in files if f["height"] > f["width"]]
    pool = portrait or files
    if not pool:
        return None
    # closest to 1920 tall, prefer >= 1280, avoid huge 4K downloads
    def score(f):
        h = f["height"] if f["height"] > f["width"] else f["width"]
        penalty = 0 if 1280 <= h <= 2160 else 2000
        return abs(h - 1920) + penalty
    return min(pool, key=score)


def pexels_search(query, key, page=1):
    r = requests.get(PEXELS_SEARCH, headers={"Authorization": key}, timeout=30,
                     params={"query": query, "orientation": "portrait", "size": "medium", "per_page": 15, "page": page})
    if r.status_code == 429:
        raise RuntimeError("Pexels rate limit")
    r.raise_for_status()
    return r.json().get("videos", [])


def pexels_clip(queries, need_dur, used_ids, workdir, idx, key):
    for q in queries:
        q = (q or "").strip()
        if not q:
            continue
        try:
            vids = pexels_search(q, key)
        except Exception as e:  # noqa: BLE001
            log(f"  Pexels search failed for '{q}': {e}")
            continue
        # prefer unused, long-enough, portrait clips
        cands = [v for v in vids if v["id"] not in used_ids]
        cands.sort(key=lambda v: (v.get("height", 0) <= v.get("width", 1), v.get("duration", 0) < need_dur))
        for v in cands[:6]:
            f = _best_file(v)
            if not f:
                continue
            path = workdir / f"clip_{idx}.mp4"
            try:
                _download(f["link"], path)
            except Exception as e:  # noqa: BLE001
                log(f"  download failed: {e}")
                continue
            used_ids.add(v["id"])
            return {"kind": "video", "path": path, "id": v["id"], "query": q, "credit": v.get("user", {}).get("name", "")}
    return None


# ───────────────────────── Wikipedia images ─────────────────────────
def wiki_images(title, cfg, workdir, limit=8):
    if not title:
        return []
    try:
        r = requests.get(WIKI_API, timeout=30, headers={"User-Agent": user_agent(cfg)}, params={
            "action": "query", "format": "json", "formatversion": 2, "generator": "images",
            "titles": title, "gimlimit": 40, "prop": "imageinfo", "iiprop": "url|mime|size", "iiurlwidth": 1280,
        })
        r.raise_for_status()
        pages = r.json().get("query", {}).get("pages", [])
    except Exception as e:  # noqa: BLE001
        log(f"  Wikipedia images failed: {e}")
        return []
    bad = ("logo", "icon", "flag", "symbol", "edit-clear", "commons-", "wiki", "question_book", "padlock", "map")
    out = []
    for p in pages:
        name = p.get("title", "").lower()
        info = (p.get("imageinfo") or [{}])[0]
        if info.get("mime") not in ("image/jpeg", "image/png") or any(b in name for b in bad):
            continue
        if info.get("width", 0) < 500 or info.get("height", 0) < 400:
            continue
        url = info.get("thumburl") or info.get("url")
        path = workdir / f"wiki_{len(out)}.jpg"
        try:
            _download(url, path, headers={"User-Agent": user_agent(cfg)}, max_mb=15)
            Image.open(path).verify()
            out.append(path)
        except Exception:  # noqa: BLE001
            continue
        if len(out) >= limit:
            break
    return out


def compose_still(img_path, out_path):
    """Portrait frame: blurred, darkened copy as backdrop + the photo with rounded corners."""
    im = Image.open(img_path).convert("RGB")
    bg = ImageOps.fit(im, (W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(38))
    bg = Image.blend(bg, Image.new("RGB", (W, H), (10, 6, 25)), 0.45)
    fg = ImageOps.contain(im, (W - 150, int(H * 0.50)), Image.LANCZOS)
    mask = Image.new("L", fg.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, fg.size[0] - 1, fg.size[1] - 1], radius=42, fill=255)
    shadow = Image.new("RGBA", (fg.size[0] + 120, fg.size[1] + 120), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle([60, 70, fg.size[0] + 60, fg.size[1] + 70], radius=48, fill=(0, 0, 0, 170))
    shadow = shadow.filter(ImageFilter.GaussianBlur(28))
    x = (W - fg.size[0]) // 2
    y = int(H * 0.40) - fg.size[1] // 2
    canvas = bg.convert("RGBA")
    canvas.alpha_composite(shadow, (x - 60, y - 60))
    canvas.paste(fg, (x, y), mask)
    canvas.convert("RGB").save(out_path, quality=94)
    return out_path


# ───────────────────────── Orchestration ─────────────────────────
def plan_visuals(script, scene_durs, cfg, history, workdir, offline=False):
    key = os.environ.get("PEXELS_API_KEY", "").strip()
    used = set(history.get("recent_clip_ids", []))
    this_video = set()
    scenes = []
    wiki_pool = None
    label_words = " ".join(script.get("label", "").lower().split()[:2])
    for i, (s, d) in enumerate(zip(script["sentences"], scene_durs)):
        media = None
        if not offline and key:
            q = s.get("visual", "")
            queries = [q, " ".join(q.split()[:2]), script.get("wiki_title", ""), label_words]
            media = pexels_clip(queries, d, used | this_video, workdir, i, key)
            if media:
                this_video.add(media["id"])
        if media is None and not offline and key:
            # keep the look consistent: reuse an earlier clip from this video (different moment)
            prev = [m for m in scenes if m["kind"] == "video"]
            if prev:
                media = dict(random.choice(prev), query="reused")
        if media is None and not offline:
            if wiki_pool is None:
                wiki_pool = wiki_images(script.get("wiki_title") or script.get("topic"), cfg, workdir)
                random.shuffle(wiki_pool)
            if wiki_pool:
                src = wiki_pool[i % len(wiki_pool)]
                media = {"kind": "image", "path": compose_still(src, workdir / f"still_{i}.jpg")}
        if media is None:
            media = {"kind": "emoji", "emoji": s.get("emoji") or "✨"}
        log(f"  scene {i + 1}: {media['kind']}" + (f" ({media.get('query')})" if media.get("query") else ""))
        scenes.append(media)
    # end card: the brand logo appears over the last scene, so drop the emoji there
    if scenes and scenes[-1]["kind"] == "emoji":
        scenes[-1] = {"kind": "blank"}
    history["recent_clip_ids"] = list(history.get("recent_clip_ids", [])) + sorted(this_video)
    return scenes
