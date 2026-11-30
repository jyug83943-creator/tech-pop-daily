"""Render a researched edit with explicit web assets and frame-accurate clip in-points.

python -m src.storyboard assets/apollo_storyboard.json --download-only
python -m src.storyboard assets/apollo_storyboard.json --render-only
This command creates review artifacts only; it never publishes or changes rotation history.
"""
import argparse
import html
import json
import re
from pathlib import Path

import requests
from PIL import Image

from . import captions, creative, music, production_review, render, shorts_playbook, tts, upload, visuals
from .common import OUT, load_config, load_history, log, slugify, user_agent


def download_assets(plan, work, cfg):
    records = {}
    for name, asset in plan["assets"].items():
        suffix = ".mp4" if asset["kind"] == "video" else ".jpg"
        target = work / f"source_{name}{suffix}"
        url = asset.get("url")
        page = asset["source_url"]
        credit = asset.get("credit", "")
        license_name = asset.get("license", "")
        if asset.get("nasa_id"):
            r = requests.get("https://images-api.nasa.gov/asset/" + asset["nasa_id"], timeout=30)
            r.raise_for_status()
            urls = [x["href"].replace("http://", "https://") for x in r.json()["collection"]["items"]]
            url = next(u for u in urls if u.endswith("~medium.mp4"))
        elif asset.get("commons_file"):
            r = requests.get(visuals.COMMONS_API, timeout=30, headers={"User-Agent": user_agent(cfg)},
                             params={"action": "query", "format": "json", "formatversion": 2,
                                     "titles": "File:" + asset["commons_file"], "prop": "imageinfo",
                                     "iiprop": "url|extmetadata", "iiurlwidth": 1600})
            r.raise_for_status()
            info = r.json()["query"]["pages"][0]["imageinfo"][0]
            metadata = info["extmetadata"]
            license_name = metadata.get("LicenseShortName", {}).get("value", "")
            if not visuals._OK_LICENSE.match(license_name):
                raise ValueError(f"Unapproved image license: {name}: {license_name}")
            artist = html.unescape(re.sub(r"<[^>]+>", "", metadata.get("Artist", {}).get("value", "NASA")))
            credit = f"{artist.strip()} / Wikimedia Commons ({license_name})"
            url = info.get("thumburl") or info["url"]
        if not credit or not license_name:
            raise ValueError(f"Missing credit or license: {name}")
        if not target.exists() or target.stat().st_size == 0:
            log(f"Downloading {name}")
            pending = target.with_suffix(target.suffix + ".part")
            visuals._download(url, pending, headers={"User-Agent": user_agent(cfg)}, max_mb=200)
            pending.replace(target)
        if asset["kind"] == "image":
            with Image.open(target) as im:
                im.verify()
        elif render.ffprobe_duration(target) <= 0:
            raise ValueError(f"Invalid footage: {target}")
        records[name] = dict(asset, path=str(target), url=url, source_url=page,
                             credit=credit, license=license_name)
    (work / "sources.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
    return records


def produce(plan, records, work, cfg):
    cfg = creative.configure(cfg, plan)
    available_profiles = cfg.get("voice", {}).get("profiles", [])
    if plan.get("creative", {}).get("vary_style", cfg.get("creative", {}).get("vary_each_reel", True)):
        cfg = creative.for_reel(cfg, plan["name"], preset=plan.get("creative", {}).get("preset"))
        # Individual storyboard choices still win over automatic combinations.
        overrides = dict(plan.get("creative", {}))
        overrides.pop("preset", None)
        cfg = creative.configure(cfg, {"creative": overrides})
    script = plan["script"]
    cfg["cartoon"].update(creative.cartoon_settings(cfg, script))
    if plan.get("voice_profile"):
        cfg = dict(cfg, voice=dict(cfg["voice"]))
        cfg["voice"]["profiles"] = [p for p in available_profiles if p["name"] == plan["voice_profile"]]
        if not cfg["voice"]["profiles"]:
            raise ValueError("Unknown requested voice profile")
    cfg = tts.select_profile(cfg, script.get("episode", {}).get("series_id") or script["topic"])
    sentences = script["sentences"]
    voice_file = work / "voice_timings.json"
    if voice_file.exists():
        voice = json.loads(voice_file.read_text(encoding="utf-8"))
        voice["wav"] = Path(voice["wav"])
        if [s["text"] for s in voice["sentences"]] != [s["text"] for s in sentences]:
            raise ValueError("Narration changed; use a new storyboard name to regenerate voice")
        if plan.get("voice_profile") and voice.get("voice_profile") != plan["voice_profile"]:
            raise ValueError("Voice profile changed; use a new storyboard name to regenerate voice")
    else:
        log("Recording the new narration")
        voice = tts.synthesize([s["text"] for s in sentences], cfg, work)
        voice_file.write_text(json.dumps(voice, default=str, indent=2), encoding="utf-8")
    if cfg.get("creative", {}).get("recipe"):
        cfg["creative"]["recipe"]["voice"] = voice.get("voice_profile", cfg["voice"].get("profile_name"))
    total = voice["duration"] + 0.3
    durs = render.scene_durations(voice, total)
    scenes = []
    for i, (sentence, dur) in enumerate(zip(sentences, durs)):
        source = records[sentence["asset"]]
        media = dict(source, path=Path(source["path"]))
        for field in ("transition", "transition_seconds", "motion", "motion_curve", "effect", "crop_position", "zoom_amount"):
            if field in sentence:
                media[field] = sentence[field]
        if media["kind"] == "image":
            # "framing": "card" keeps a small or detailed source whole instead of cropping it full-bleed.
            fullscreen = cfg.get("visuals", {}).get("fullscreen") and sentence.get("framing") != "card"
            media["path"] = visuals.compose_still(media["path"], work / f"still_{i}.jpg",
                                                 -2 if fullscreen else -1,
                                                 media.get("crop_position", (.5, .5)))
        else:
            media["start"] = sentence.get("start", 0)
            if media["start"] + dur > render.ffprobe_duration(media["path"]):
                raise ValueError(f"Clip {i} exceeds available footage")
        scenes.append(media)
    scenes = render.direct_scenes(scenes, cfg, durs, [s.get("kind", "fact") for s in sentences])
    check = shorts_playbook.predict(script, durs, total)
    log(f"Edit check: {check['status']}; {total:.1f}s; {len(scenes)} shots")
    track = music.get_music(total, work, 196911)
    ass = captions.build_ass(voice["words"], script["label"], cfg["channel"]["handle"], total,
                              work / "captions.ass", **creative.caption_options(cfg),
                              sentence_timings=voice["sentences"], script_sentences=sentences,
                              end_overlay=creative.closing_line(cfg, script),
                              overlay_y=600 if cfg.get("cartoon", {}).get("enabled") else 1570,
                              overlay_seconds=cfg.get("engagement", {}).get("overlay_seconds", 2.2))
    content = ass.read_text(encoding="utf-8")
    position = 0.0
    for scene, dur in zip(scenes, durs):
        credit = captions._safe_text(scene["credit"])
        credit_size = captions._fit_size(credit, "Poppins SemiBold", 25, 880)
        content += (f"Dialogue: 1,{captions._ass_time(position)},{captions._ass_time(position + dur)},"
                    f"Handle,,0,0,0,,{{\\an5\\pos(540,1270)\\fs{credit_size}}}{credit}\n")
        position += dur
    ass.write_text(content, encoding="utf-8")
    output = OUT / f"{slugify(plan['name'])}.mp4"
    render.render_video(scenes, durs, voice, track, ass, total, cfg, work, output,
                        style_seed=196911, template_id=0, show_end_logo=False)
    cover = render.extract_cover(output, 1.4)
    credits = list(dict.fromkeys(s["credit"] + " — " + s["source_url"] for s in scenes))
    meta = upload.build_metadata(script, cfg, credits)
    meta["related_video_suggestion"] = shorts_playbook.related_video_suggestion(script, load_history())
    meta["cover"] = str(cover)
    from . import discovery
    discovery.write_pack(output, meta)
    artifact = {"meta": meta, "script": script, "sources": records, "check": check,
                "production": creative.production_record(cfg, script),
                "seconds": total, "scene_durations": durs,
                "media": [{k: str(v) if k == "path" else v for k, v in m.items()} for m in scenes],
                "quality_checks": {"shorts": check, "visuals": visuals.assess_visuals(scenes, cfg)},
                "voice_profile": voice.get("voice_profile"),
                "shots": [{"asset": s["asset"], "seconds": d} for s, d in zip(sentences, durs)]}
    artifact["quality_checks"]["master"] = production_review.build_review(output, artifact, cfg, work)
    output.with_suffix(".json").write_text(json.dumps(artifact, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"Ready for review: {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("storyboard", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--download-only", action="store_true")
    mode.add_argument("--render-only", action="store_true")
    args = parser.parse_args()
    plan = json.loads(args.storyboard.read_text(encoding="utf-8"))
    if not plan.get("script", {}).get("sentences"):
        raise SystemExit("Draft has no narration. Add researched sources, assets and script sentences before rendering.")
    cfg = load_config()
    work = OUT / ("work_" + slugify(plan["name"]))
    work.mkdir(parents=True, exist_ok=True)
    records = (json.loads((work / "sources.json").read_text(encoding="utf-8")) if args.render_only
               else download_assets(plan, work, cfg))
    if not args.download_only:
        produce(plan, records, work, cfg)


if __name__ == "__main__":
    main()
