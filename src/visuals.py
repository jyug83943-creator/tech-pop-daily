"""Finds a visual for every sentence.

Priority per scene:
  1. Pexels portrait stock video (free API key, free licence, no attribution required)
  2. Images from the Wikipedia article (shown with a blurred backdrop + slow zoom)
  3. Animated brand gradient with a big emoji (always works, even offline)
"""
import os
import random
import re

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


def compose_still(img_path, out_path, style=0):
    """Build one of six materially different portrait compositions."""
    im = Image.open(img_path).convert("RGB")
    bg = ImageOps.fit(im, (W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(38))
    tints = [(10, 6, 25), (3, 22, 30), (30, 8, 8), (9, 28, 17), (28, 18, 3), (18, 7, 30)]
    bg = Image.blend(bg, Image.new("RGB", (W, H), tints[style % 6]), 0.48)
    if style % 6 == 1:  # cinematic full bleed
        full = ImageOps.fit(im, (W, H), Image.LANCZOS)
        shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shade)
        sd.rectangle((0, 0, W, 470), fill=(0, 0, 0, 125))
        sd.rectangle((0, 1180, W, H), fill=(0, 0, 0, 145))
        out = full.convert("RGBA"); out.alpha_composite(shade)
        out.convert("RGB").save(out_path, quality=94); return out_path
    if style % 6 == 2:  # tall editorial panel
        fg = ImageOps.fit(im, (760, 1180), Image.LANCZOS)
    elif style % 6 == 3:  # wide documentary frame
        fg = ImageOps.fit(im, (W - 80, 680), Image.LANCZOS)
    elif style % 6 == 4:  # compact floating card
        fg = ImageOps.contain(im, (760, 760), Image.LANCZOS)
    else:
        fg = ImageOps.contain(im, (W - 150, int(H * 0.50)), Image.LANCZOS)
    mask = Image.new("L", fg.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, fg.size[0] - 1, fg.size[1] - 1], radius=42, fill=255)
    shadow = Image.new("RGBA", (fg.size[0] + 120, fg.size[1] + 120), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle([60, 70, fg.size[0] + 60, fg.size[1] + 70], radius=48, fill=(0, 0, 0, 170))
    shadow = shadow.filter(ImageFilter.GaussianBlur(28))
    x = (W - fg.size[0]) // 2
    if style % 6 == 2:
        x = 80 if style % 2 == 0 else W - fg.size[0] - 80
    y_positions = [int(H * 0.40), int(H * 0.50), int(H * 0.47), int(H * 0.42), int(H * 0.46), int(H * 0.38)]
    y = y_positions[style % 6] - fg.size[1] // 2
    canvas = bg.convert("RGBA")
    canvas.alpha_composite(shadow, (x - 60, y - 60))
    canvas.paste(fg, (x, y), mask)
    canvas.convert("RGB").save(out_path, quality=94)
    return out_path


# ───────────────────────── Photo providers ─────────────────────────
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
_OK_LICENSE = re.compile(r"^(cc0|cc[- ]by(?:[- ]sa)?|public domain|pd|attribution)", re.I)


def _save_photo(url, path, headers=None):
    _download(url, path, headers=headers, max_mb=15)
    im = Image.open(path)
    im.verify()
    im = Image.open(path)
    if min(im.size) < 500:
        raise RuntimeError("image too small")
    return path


def pexels_photo(queries, workdir, idx, key, used_ids, style=0):
    for q in queries:
        q = (q or "").strip()
        if not q:
            continue
        try:
            r = requests.get("https://api.pexels.com/v1/search", headers={"Authorization": key}, timeout=30,
                             params={"query": q, "orientation": "portrait", "per_page": 12})
            r.raise_for_status()
            photos = r.json().get("photos", [])
        except Exception as e:  # noqa: BLE001
            log(f"  Pexels photo search failed for '{q}': {e}")
            continue
        for ph in photos:
            pid = f"pxp{ph['id']}"
            if pid in used_ids:
                continue
            path = workdir / f"photo_{idx}.jpg"
            try:
                _save_photo(ph["src"].get("large2x") or ph["src"]["large"], path)
            except Exception:  # noqa: BLE001
                continue
            used_ids.add(pid)
            return {"kind": "image", "path": compose_still(path, workdir / f"still_{idx}.jpg", style), "id": pid,
                    "query": q, "credit": ph.get("photographer", "")}
    return None


def unsplash_photo(queries, workdir, idx, key, used_ids, style=0):
    for q in queries:
        q = (q or "").strip()
        if not q:
            continue
        try:
            r = requests.get("https://api.unsplash.com/search/photos", timeout=30,
                             headers={"Authorization": f"Client-ID {key}"},
                             params={"query": q, "orientation": "portrait", "per_page": 10})
            r.raise_for_status()
            photos = r.json().get("results", [])
        except Exception as e:  # noqa: BLE001
            log(f"  Unsplash failed for '{q}': {e}")
            continue
        for ph in photos:
            pid = f"un{ph['id']}"
            if pid in used_ids:
                continue
            path = workdir / f"unsplash_{idx}.jpg"
            try:
                _save_photo(ph["urls"]["regular"], path)
            except Exception:  # noqa: BLE001
                continue
            used_ids.add(pid)
            return {"kind": "image", "path": compose_still(path, workdir / f"still_{idx}.jpg", style), "id": pid,
                    "query": q, "credit": ph.get("user", {}).get("name", "") + " / Unsplash"}
    return None


def commons_photo(queries, cfg, workdir, idx, used_ids, style=0):
    """Free-licence photos (CC / public domain) from Wikimedia Commons, with attribution text."""
    for q in queries:
        q = (q or "").strip()
        if not q:
            continue
        try:
            r = requests.get(COMMONS_API, timeout=30, headers={"User-Agent": user_agent(cfg)}, params={
                "action": "query", "format": "json", "formatversion": 2, "generator": "search",
                "gsrsearch": f"{q} filetype:bitmap", "gsrnamespace": 6, "gsrlimit": 15,
                "prop": "imageinfo", "iiprop": "url|mime|size|extmetadata", "iiurlwidth": 1280,
            })
            r.raise_for_status()
            pages = r.json().get("query", {}).get("pages", [])
        except Exception as e:  # noqa: BLE001
            log(f"  Commons search failed for '{q}': {e}")
            continue
        for p in sorted(pages, key=lambda x: x.get("index", 99)):
            info = (p.get("imageinfo") or [{}])[0]
            meta = info.get("extmetadata", {})
            lic = (meta.get("LicenseShortName", {}).get("value") or "")
            name = p.get("title", "").lower()
            if info.get("mime") not in ("image/jpeg", "image/png") or not _OK_LICENSE.match(lic):
                continue
            if "nc" in lic.lower().split() or "-nc" in lic.lower() or "nd" in lic.lower().split():
                continue
            if info.get("width", 0) < 600 or any(b in name for b in ("logo", "icon", "flag", "map", "signature", "diagram")):
                continue
            pid = f"cm{p.get('pageid')}"
            if pid in used_ids:
                continue
            path = workdir / f"commons_{idx}.jpg"
            try:
                _save_photo(info.get("thumburl") or info["url"], path, headers={"User-Agent": user_agent(cfg)})
            except Exception:  # noqa: BLE001
                continue
            artist = re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value") or "").strip()[:60]
            used_ids.add(pid)
            return {"kind": "image", "path": compose_still(path, workdir / f"still_{idx}.jpg", style), "id": pid,
                    "query": q, "credit": f"{artist or 'Unknown'} / Wikimedia Commons ({lic})"}
    return None


# ───────────────────────── Orchestration ─────────────────────────
def plan_visuals(script, scene_durs, cfg, history, workdir, offline=False, visual_seed=0, template_id=0):
    pex_key = os.environ.get("PEXELS_API_KEY", "").strip()
    uns_key = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
    order = cfg.get("visuals", {}).get("order", ["pexels_video", "pexels_photo", "unsplash", "commons", "wiki_article"])
    used = set(history.get("recent_clip_ids", []))
    this_video = set()
    scenes = []
    wiki_pool = None
    people = bool(script.get("people"))
    label_words = " ".join(script.get("label", "").lower().split()[:2])
    for i, (s, d) in enumerate(zip(script["sentences"], scene_durs)):
        media = None
        scene_style = (template_id + i + visual_seed % 3) % 6
        q = s.get("visual", "")
        queries = [q, " ".join(q.split()[:2]), script.get("wiki_title", ""), label_words]
        providers = list(order)
        if people and "commons" in providers:      # celebs / founders: real photos first
            providers.remove("commons")
            providers.insert(0, "commons")
        for prov in providers if not offline else []:
            if prov == "pexels_video" and pex_key:
                media = pexels_clip(queries, d, used | this_video, workdir, i, pex_key)
            elif prov == "pexels_photo" and pex_key:
                media = pexels_photo(queries, workdir, i, pex_key, used | this_video, scene_style)
            elif prov == "unsplash" and uns_key:
                media = unsplash_photo(queries, workdir, i, uns_key, used | this_video, scene_style)
            elif prov == "commons":
                media = commons_photo(queries, cfg, workdir, i, used | this_video, scene_style)
            elif prov == "wiki_article":
                if wiki_pool is None:
                    wiki_pool = wiki_images(script.get("wiki_title") or script.get("topic"), cfg, workdir)
                    random.shuffle(wiki_pool)
                if wiki_pool:
                    media = {"kind": "image", "path": compose_still(
                        wiki_pool[i % len(wiki_pool)], workdir / f"still_{i}.jpg", scene_style)}
            if media:
                if media.get("id"):
                    this_video.add(media["id"])
                break
        if media is None and not offline:
            prev = [m for m in scenes if m["kind"] in ("video", "image")]
            if prev:
                media = dict(random.choice(prev), query="reused", credit="")
        if media is None:
            media = {"kind": "emoji", "emoji": s.get("emoji") or "✨"}
        log(f"  scene {i + 1}: {media['kind']}" + (f" ({media.get('query')})" if media.get("query") else ""))
        scenes.append(media)
    if scenes and scenes[-1]["kind"] == "emoji":
        scenes[-1] = {"kind": "blank"}
    history["recent_clip_ids"] = list(history.get("recent_clip_ids", [])) + sorted(this_video)
    return scenes
