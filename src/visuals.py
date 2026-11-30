"""Subject-specific archival footage and credited photos, with stock fallbacks."""
import os
import html
import random
import re

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from .common import log, user_agent

PEXELS_SEARCH = "https://api.pexels.com/videos/search"
WIKI_API = "https://en.wikipedia.org/w/api.php"
W, H = 1080, 1920


# Full-bleed 1080x1920 crops of a landscape photo scale it up to fill the height,
# so a 1280px-wide source looks soft. Rank pictures by that enlargement.
MAX_UPSCALE = 1.4
THUMB_WIDTH = 2160


def upscale_factor(info):
    """How much a source must be enlarged to fill the 1080x1920 frame; unknown size sorts last."""
    w, h = info.get("width") or 0, info.get("height") or 0
    return max(W / w, H / h) if w and h else float("inf")


def media_matches(query, title, description=""):
    """Check the asset's own description, not search-engine ranking alone."""
    ignored = {"the", "and", "with", "for", "from", "close", "closeup", "portrait",
               "vintage", "original", "early", "modern", "old", "circa", "prototype"}
    def tokens(text):
        words = set(re.findall(r"[a-z0-9]+", html.unescape(re.sub(r"<[^>]+>", " ", text)).lower()))
        if "mice" in words:
            words.add("mouse")
        return {w for w in words if len(w) >= 3 and w not in ignored}
    wanted = tokens(query)
    actual = tokens(title + " " + description)
    if not wanted:
        return False
    if {"computer", "mouse"} <= wanted and actual & {"pet", "pets", "rodent", "rodents"}:
        return False
    needed = min(len(wanted), max(2, (len(wanted) + 1) // 2))
    return len(wanted & actual) >= needed


def _download(url, path, headers=None, max_mb=80):
    from pathlib import Path
    path = Path(path)
    pending = path.with_suffix(path.suffix + ".part")
    try:
        with requests.get(url, stream=True, timeout=60, headers=headers or {}) as r:
            r.raise_for_status()
            size = 0
            with pending.open("wb") as f:
                for chunk in r.iter_content(1 << 16):
                    size += len(chunk)
                    if size > max_mb * 1024 * 1024:
                        raise RuntimeError("file too large")
                    f.write(chunk)
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)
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
            if not media_matches(q, v.get("url", "").replace("-", " ")):
                continue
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
            return {"kind": "video", "path": path, "id": v["id"], "query": q,
                    "source_url": v.get("url", ""), "license": "Pexels License", "provider": "pexels",
                    "credit": f"{v.get('user', {}).get('name', 'Pexels')} / Pexels ({v.get('url', '')})"}
    return None


# ───────────────────────── Wikipedia images ─────────────────────────
def wiki_images(title, cfg, workdir, limit=8):
    if not title:
        return []
    try:
        r = requests.get(WIKI_API, timeout=30, headers={"User-Agent": user_agent(cfg)}, params={
            "action": "query", "format": "json", "formatversion": 2, "generator": "images",
            "titles": title, "gimlimit": 40, "prop": "imageinfo", "iiprop": "url|mime|size|extmetadata", "iiurlwidth": THUMB_WIDTH,
        })
        r.raise_for_status()
        pages = r.json().get("query", {}).get("pages", [])
    except Exception as e:  # noqa: BLE001
        log(f"  Wikipedia images failed: {e}")
        return []
    max_up = cfg.get("visuals", {}).get("max_upscale", MAX_UPSCALE)
    pages = sorted(pages, key=lambda p: upscale_factor((p.get("imageinfo") or [{}])[0]) > max_up)
    bad = ("logo", "icon", "flag", "symbol", "edit-clear", "commons-", "wiki", "question_book", "padlock", "map")
    out = []
    for p in pages:
        name = p.get("title", "").lower()
        info = (p.get("imageinfo") or [{}])[0]
        metadata = info.get("extmetadata", {})
        license_name = metadata.get("LicenseShortName", {}).get("value", "")
        if not allowed_license(license_name):
            continue
        if info.get("mime") not in ("image/jpeg", "image/png") or any(b in name for b in bad):
            continue
        if info.get("width", 0) < 500 or info.get("height", 0) < 400:
            continue
        url = info.get("thumburl") or info.get("url")
        path = workdir / f"wiki_{len(out)}.jpg"
        try:
            _download(url, path, headers={"User-Agent": user_agent(cfg)}, max_mb=15)
            Image.open(path).verify()
            artist = html.unescape(re.sub(r"<[^>]+>", "", metadata.get("Artist", {}).get("value", ""))).strip()
            source_url = info.get("descriptionurl", "")
            out.append({"path": path, "id": f"wiki{p.get('pageid')}", "kind": "image",
                        "source_url": source_url, "license": license_name, "provider": "wikipedia",
                        "credit": f"{artist or 'Wikimedia'} ({license_name}; {source_url})"})
        except Exception:  # noqa: BLE001
            continue
        if len(out) >= limit:
            break
    return out


def compose_still(img_path, out_path, style=0, crop_position=(.5, .5)):
    """Build one of six materially different portrait compositions."""
    if style is None:
        return img_path  # a media-library fetch retains the original source image
    if style == -2:
        from .creative import crop_position as checked_position
        with Image.open(img_path) as source:
            im = ImageOps.fit(source.convert("RGB"), (W, H), Image.Resampling.LANCZOS,
                              centering=checked_position(crop_position))
        shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(shade)
        draw.rectangle((0, 0, W, 500), fill=(3, 10, 20, 90))
        draw.rectangle((0, 1240, W, H), fill=(3, 10, 20, 115))
        Image.alpha_composite(im.convert("RGBA"), shade).convert("RGB").save(out_path, quality=95)
        return out_path
    im = Image.open(img_path).convert("RGB")
    if style == -1:  # consistent safe areas, with the complete historical object visible
        bg = ImageOps.fit(im, (W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(40))
        bg = Image.blend(bg, Image.new("RGB", (W, H), (5, 12, 22)), 0.65)
        fg = ImageOps.contain(im, (980, 700), Image.LANCZOS)
        mask = Image.new("L", fg.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, fg.width - 1, fg.height - 1), radius=24, fill=255)
        bg.paste(fg, ((W - fg.width) // 2, 880 - fg.height // 2), mask)
        bg.save(out_path, quality=95)
        return out_path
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


def allowed_license(name):
    return bool(_OK_LICENSE.match(name)) and not re.search(r"(?:^|[-\s])(nc|nd)(?:$|[-\s])", name, re.I)


def commons_video(queries, cfg, workdir, idx, used_ids):
    """Subject-specific archival clips; no API key needed."""
    from .common import ffprobe_duration
    for query in queries[:2]:
        if not query:
            continue
        try:
            r = requests.get(COMMONS_API, timeout=25, headers={"User-Agent": user_agent(cfg)}, params={
                "action": "query", "format": "json", "formatversion": 2, "generator": "search",
                "gsrsearch": f"{query} filetype:video", "gsrnamespace": 6, "gsrlimit": 5,
                "prop": "imageinfo", "iiprop": "url|mime|size|extmetadata"})
            r.raise_for_status()
            for page in sorted(r.json().get("query", {}).get("pages", []), key=lambda p: p.get("index", 99)):
                info = (page.get("imageinfo") or [{}])[0]
                metadata = info.get("extmetadata", {})
                license_name = metadata.get("LicenseShortName", {}).get("value", "")
                pid = f"cm{page.get('pageid')}"
                if not media_matches(query, page.get("title", ""),
                                     metadata.get("ImageDescription", {}).get("value", "")):
                    continue
                if (pid in used_ids or not info.get("mime", "").startswith("video/")
                        or not allowed_license(license_name) or info.get("size", 0) > 80 * 1024 * 1024):
                    continue
                # FFmpeg probes by content, regardless of the downloaded suffix.
                target = workdir / f"archive_{idx}.webm"
                _download(info["url"], target, headers={"User-Agent": user_agent(cfg)})
                if ffprobe_duration(target) <= 0:
                    continue
                artist = html.unescape(re.sub(r"<[^>]+>", "", metadata.get("Artist", {}).get("value", ""))).strip()
                source_url = info.get("descriptionurl", "")
                return {"kind": "video", "path": target, "id": pid, "query": query,
                        "provider": "commons", "source_url": source_url, "license": license_name,
                        "credit": f"{artist or 'Wikimedia Commons'} ({license_name}; {source_url})"}
        except (requests.RequestException, RuntimeError, KeyError, ValueError) as exc:
            log(f"  Archival video search failed for '{query}': {exc}")
    return None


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
            if not media_matches(q, ph.get("alt", ""), ph.get("url", "").replace("-", " ")):
                continue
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
                    "query": q, "provider": "pexels", "source_url": ph.get("url", ""), "license": "Pexels License",
                    "credit": f"{ph.get('photographer', 'Pexels')} / Pexels ({ph.get('url', '')})"}
    return None


def _pixabay_get(kind, q, key, **extra):
    url = "https://pixabay.com/api/videos/" if kind == "video" else "https://pixabay.com/api/"
    params = {"key": key, "q": q, "safesearch": "true", "per_page": 15, **extra}
    r = requests.get(url, timeout=30, params=params)
    if r.status_code == 429:
        raise RuntimeError("Pixabay rate limit")
    r.raise_for_status()
    return r.json().get("hits", [])


def pixabay_clip(queries, need_dur, used_ids, workdir, idx, key):
    for q in queries:
        q = (q or "").strip()
        if not q:
            continue
        try:
            hits = _pixabay_get("video", q, key)
        except Exception as e:  # noqa: BLE001
            log(f"  Pixabay video search failed for '{q}': {e}")
            continue
        hits = [h for h in hits if f"pbv{h['id']}" not in used_ids]
        hits.sort(key=lambda h: h.get("duration", 0) < need_dur)
        for h in hits[:6]:
            if not media_matches(q, h.get("tags", "").replace(",", " ")):
                continue
            f = next((h["videos"][k] for k in ("large", "medium", "small")
                      if h.get("videos", {}).get(k, {}).get("url")), None)
            if not f:
                continue
            path = workdir / f"clip_{idx}.mp4"
            try:
                _download(f["url"], path)
            except Exception as e:  # noqa: BLE001
                log(f"  download failed: {e}")
                continue
            vid = f"pbv{h['id']}"
            used_ids.add(vid)
            return {"kind": "video", "path": path, "id": vid, "query": q, "provider": "pixabay",
                    "source_url": h.get("pageURL", ""), "license": "Pixabay Content License",
                    "credit": f"{h.get('user', 'Pixabay')} / Pixabay ({h.get('pageURL', '')})"}
    return None


def pixabay_photo(queries, workdir, idx, key, used_ids, style=0):
    for q in queries:
        q = (q or "").strip()
        if not q:
            continue
        try:
            hits = _pixabay_get("photo", q, key, image_type="photo", orientation="vertical", min_width=700)
        except Exception as e:  # noqa: BLE001
            log(f"  Pixabay photo search failed for '{q}': {e}")
            continue
        for h in hits:
            pid = f"pbp{h['id']}"
            if pid in used_ids or not media_matches(q, h.get("tags", "").replace(",", " ")):
                continue
            path = workdir / f"photo_{idx}.jpg"
            try:
                _save_photo(h.get("largeImageURL") or h["webformatURL"], path)
            except Exception:  # noqa: BLE001
                continue
            used_ids.add(pid)
            return {"kind": "image", "path": compose_still(path, workdir / f"still_{idx}.jpg", style), "id": pid,
                    "query": q, "provider": "pixabay", "source_url": h.get("pageURL", ""),
                    "license": "Pixabay Content License",
                    "credit": f"{h.get('user', 'Pixabay')} / Pixabay ({h.get('pageURL', '')})"}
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
            if not media_matches(q, ph.get("alt_description") or "", ph.get("description") or ""):
                continue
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
                    "query": q, "provider": "unsplash", "source_url": ph.get("links", {}).get("html", ""),
                    "license": "Unsplash License",
                    "credit": ph.get("user", {}).get("name", "") + " / Unsplash (" + ph.get("links", {}).get("html", "") + ")"}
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
                "prop": "imageinfo", "iiprop": "url|mime|size|extmetadata", "iiurlwidth": THUMB_WIDTH,
            })
            r.raise_for_status()
            pages = r.json().get("query", {}).get("pages", [])
        except Exception as e:  # noqa: BLE001
            log(f"  Commons search failed for '{q}': {e}")
            continue
        max_up = cfg.get("visuals", {}).get("max_upscale", MAX_UPSCALE)
        # Sharp pictures first; search relevance still orders each group, and
        # media_matches below still has to accept the asset's own text.
        for p in sorted(pages, key=lambda x: (upscale_factor((x.get("imageinfo") or [{}])[0]) > max_up,
                                              x.get("index", 99))):
            info = (p.get("imageinfo") or [{}])[0]
            meta = info.get("extmetadata", {})
            lic = (meta.get("LicenseShortName", {}).get("value") or "")
            name = p.get("title", "").lower()
            if not media_matches(q, name, meta.get("ImageDescription", {}).get("value", "")):
                continue
            if info.get("mime") not in ("image/jpeg", "image/png") or not allowed_license(lic):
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
                    "query": q, "provider": "commons", "source_url": info.get("descriptionurl", ""), "license": lic,
                    "credit": f"{html.unescape(artist) or 'Wikimedia Commons'} ({lic}; {info.get('descriptionurl', '')})"}
    return None


def openverse_photo(queries, cfg, workdir, idx, used_ids, style=0):
    """CC0 / public-domain / CC BY / CC BY-SA photos from Openverse (Flickr, museums, ...); no key needed.

    Wikimedia is excluded because the `commons` provider already searches it with richer metadata.
    """
    from . import openverse
    max_up = cfg.get("visuals", {}).get("max_upscale", MAX_UPSCALE)
    for q in queries:
        q = (q or "").strip()
        if not q:
            continue
        try:
            results = openverse.search("images", q, cfg, license_type="commercial,modification",
                                       excluded_source="wikimedia", category="photograph")
        except Exception as e:  # noqa: BLE001
            log(f"  Openverse search failed for '{q}': {e}")
            continue
        for item in sorted(results, key=lambda x: upscale_factor(x) > max_up):
            if not openverse.reusable(item) or not item.get("url"):
                continue
            tags = " ".join(t.get("name", "") for t in item.get("tags") or [] if isinstance(t, dict))
            title = item.get("title") or ""
            # Tags on Openverse are loose (a Met "box with cover" is tagged computer mouse), so the
            # title must carry at least one of the query's own words too.
            title_words = set(re.findall(r"[a-z0-9]+", title.lower()))
            if not media_matches(q, title, tags) or not title_words & set(re.findall(r"[a-z0-9]{2,}", q.lower())) - {"the", "and", "vintage", "old"}:
                continue
            if (item.get("width") or 0) < 600 or any(b in title.lower() for b in ("logo", "icon", "flag", "map", "diagram")):
                continue
            pid = f"ov{item['id']}"
            if pid in used_ids:
                continue
            path = workdir / f"openverse_{idx}.jpg"
            try:
                _save_photo(item["url"], path, headers={"User-Agent": user_agent(cfg)})
            except Exception:  # noqa: BLE001
                # Hosts like Flickr throttle bursts; Openverse proxies the same file.
                try:
                    _save_photo(f"{openverse.API}/images/{item['id']}/thumb/?full_size=true&compressed=false",
                                path, headers={"User-Agent": user_agent(cfg)})
                except Exception:  # noqa: BLE001
                    continue
            used_ids.add(pid)
            return {"kind": "image", "path": compose_still(path, workdir / f"still_{idx}.jpg", style), "id": pid,
                    "query": q, "provider": "openverse", "source_url": item.get("foreign_landing_url", ""),
                    "license": openverse.license_name(item), "credit": openverse.credit(item)}
    return None


# ───────────────────────── Orchestration ─────────────────────────
def plan_visuals(script, scene_durs, cfg, history, workdir, offline=False, visual_seed=0, template_id=0):
    pex_key = os.environ.get("PEXELS_API_KEY", "").strip()
    uns_key = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
    pbx_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    order = cfg.get("visuals", {}).get("order", ["pexels_video", "pexels_photo", "unsplash", "commons", "wiki_article"])
    used = set(history.get("recent_clip_ids", []))
    this_video = set()
    seen_sources = set()
    scenes = []
    wiki_pool = None
    people = bool(script.get("people"))
    for i, (s, d) in enumerate(zip(script["sentences"], scene_durs)):
        media = None
        scene_style = (-2 if cfg.get("visuals", {}).get("fullscreen") else
                       -1 if cfg.get("visuals", {}).get("documentary_layout") else (template_id + i + visual_seed % 3) % 6)
        q = s.get("visual", "")
        # Shortening to two words turned "wooden computer mouse" into a wood
        # search. Retain the literal object and article identity.
        queries = list(dict.fromkeys(x for x in (q, script.get("wiki_title") or script.get("topic")) if x))
        providers = list(order)
        # Alternate motion and documentary detail; do not force every beat into
        # a stock video just because that provider happens to be first.
        if i % 2 and "commons" in providers:
            providers.remove("commons")
            providers.insert(0, "commons")
        if people and "commons" in providers:      # celebs / founders: real photos first
            providers.remove("commons")
            providers.insert(0, "commons")
        providers = providers if not offline else ["library"]
        # Recent history is a preference across reels. Do not exhaust a rare
        # subject's archive and then repeat one picture inside this reel.
        pending = [(p, False) for p in providers] + [(p, True) for p in providers]
        duplicate_retries = {}
        while pending:
            prov, allow_recent = pending.pop(0)
            excluded = this_video if allow_recent else used | this_video
            if prov == "library":
                from . import media_library
                media = media_library.find(queries, excluded, prefer_video=i % 2 == 0)
                if media and media["kind"] == "image":
                    media["path"] = compose_still(media["path"], workdir / f"still_{i}.jpg", scene_style)
            elif prov == "commons_video":
                media = commons_video(queries, cfg, workdir, i, excluded)
            elif prov == "pexels_video" and pex_key:
                media = pexels_clip(queries, d, excluded, workdir, i, pex_key)
            elif prov == "pexels_photo" and pex_key:
                media = pexels_photo(queries, workdir, i, pex_key, excluded, scene_style)
            elif prov == "pixabay_video" and pbx_key:
                media = pixabay_clip(queries, d, excluded, workdir, i, pbx_key)
            elif prov == "pixabay_photo" and pbx_key:
                media = pixabay_photo(queries, workdir, i, pbx_key, excluded, scene_style)
            elif prov == "unsplash" and uns_key:
                media = unsplash_photo(queries, workdir, i, uns_key, excluded, scene_style)
            elif prov == "commons":
                media = commons_photo(queries, cfg, workdir, i, excluded, scene_style)
            elif prov == "openverse":
                media = openverse_photo(queries, cfg, workdir, i, excluded, scene_style)
            elif prov == "wiki_article":
                if wiki_pool is None:
                    wiki_pool = wiki_images(script.get("wiki_title") or script.get("topic"), cfg, workdir)
                    random.Random(visual_seed).shuffle(wiki_pool)
                if wiki_pool:
                    candidates = [m for m in wiki_pool if m["id"] not in this_video]
                    if candidates:
                        chosen = candidates[0]
                        media = dict(chosen, path=compose_still(chosen["path"], workdir / f"still_{i}.jpg", scene_style))
            if media:
                if media.get("id"):
                    this_video.add(media["id"])
                identity = str(media.get("source_url") or media.get("id") or media.get("path"))
                if identity in seen_sources:
                    # A library copy, Commons result and article image can have
                    # different IDs but still refer to exactly the same source.
                    # Try the next asset from that provider before reusing it.
                    media = None
                    duplicate_retries[prov] = duplicate_retries.get(prov, 0) + 1
                    if duplicate_retries[prov] <= len(this_video) + 2:
                        pending.insert(0, (prov, allow_recent))
                    continue
                seen_sources.add(identity)
                break
        if media is None:
            prev = [m for m in scenes if m["kind"] in ("video", "image")]
            if prev:
                media = dict(random.Random(visual_seed + i).choice(prev), query="reused", reused=True)
        if media is None:
            media = {"kind": "emoji", "emoji": s.get("emoji") or "✨"}
        if media["kind"] == "image" and cfg.get("visuals", {}).get("documentary_layout"):
            media["preserve_frame"] = True
        log(f"  scene {i + 1}: {media['kind']}" + (f" ({media.get('query')})" if media.get("query") else ""))
        scenes.append(media)
    if scenes and scenes[-1]["kind"] == "emoji":
        scenes[-1] = {"kind": "blank"}
    history["recent_clip_ids"] = list(history.get("recent_clip_ids", [])) + sorted(this_video, key=str)
    return scenes


def assess_visuals(scenes, cfg):
    """Review actual fetched media before publishing; animation is not evidence."""
    count = len(scenes)
    real = [m for m in scenes if m.get("kind") in ("video", "image")]
    unique = {str(m.get("source_url") or m.get("id") or m.get("path")) for m in real}
    ratio = len(real) / count if count else 0
    unique_ratio = len(unique) / count if count else 0
    settings = cfg.get("visuals", {})
    risks = []
    if ratio < settings.get("min_real_media_ratio", 0.85):
        risks.append("too many scenes lack real photos or footage")
    if unique_ratio < settings.get("min_unique_media_ratio", 0.70):
        risks.append("too many scenes repeat the same visual")
    if any(not m.get("credit") or not m.get("license") or not m.get("source_url") for m in real):
        risks.append("some media lack a source, license or credit")
    return {"status": "PASS" if not risks else "WARN", "risks": risks,
            "real_media_ratio": round(ratio, 3), "unique_media_ratio": round(unique_ratio, 3)}
