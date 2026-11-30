"""Make one Short end to end:  script -> voice -> visuals -> music -> captions -> render -> upload.

Usage
  python -m src.main                 # make + upload (used by GitHub Actions)
  python -m src.main --no-upload     # make only, video lands in out/
  python -m src.main --offline --fact-id octopus-hearts --no-upload   # no internet needed
  python -m src.main --queue         # make one evergreen video into queue/ (see src/reelqueue.py)
"""
import argparse
import json
import os
import shutil
import sys
import time

from . import captions, creative, discovery, effects, episodes, hindi, learn, music, production_review, render, script_gen, shorts_playbook, tts, upload, visuals, visual_beats
from .common import OUT, QUEUE, load_config, load_history, log, save_history, slugify


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--offline", action="store_true", help="use the built-in fact bank and offline visuals")
    ap.add_argument("--fact-id", help="force a specific fallback fact (see assets/fallback_facts.json)")
    ap.add_argument("--keep-work", action="store_true")
    ap.add_argument("--queue", action="store_true",
                    help="evergreen topics only, no fallback facts, save into queue/ for later upload")
    ap.add_argument("--lang", choices=["en", "hi"], default="en",
                    help="hi = Hinglish script (Devanagari + English tech names), Hindi voice and captions")
    ap.add_argument("--voice-gender", choices=["male", "female"], default="male", help="Hindi voice (--lang hi)")
    args = ap.parse_args()

    cfg = creative.configure(load_config())
    if not args.offline:
        discovery.refresh(cfg)
    if args.queue:
        # news goes stale while it waits in the queue; the fallback bank would repeat itself
        cfg["categories"] = [c for c in cfg["categories"] if script_gen.cat_info(c).get("kind") == "wiki"]
        args.no_upload = True
    requested_upload = not args.no_upload and os.environ.get("UPLOAD", "true").lower() != "false"
    history = load_history()
    if requested_upload:
        refreshed = learn.refresh_stats(history)
        if refreshed:
            log(f"Learning: refreshed view counts for {refreshed} videos")
    stamp = time.strftime("%Y%m%d_%H%M%S")
    seed = int(time.time())
    recent_creatives = history.get("recent_creatives", [])[-8:]
    creative_id = seed % 36
    while creative_id in recent_creatives:
        creative_id = (creative_id + 1) % 36
    if cfg.get("creative", {}).get("vary_each_reel", True):
        cfg = creative.for_reel(cfg, f"{stamp}-{creative_id}", history.get("recent_styles", []))
        history.setdefault("recent_styles", []).append(cfg["creative"]["recipe"])
        history["recent_styles"] = history["recent_styles"][-12:]
    template_id = creative_id % 6
    if cfg.get("visuals", {}).get("documentary_layout"):
        template_id = 0
    caption_theme = cfg["captions"]["theme"]
    history.setdefault("recent_creatives", []).append(creative_id)
    log(f"Creative package: template {template_id + 1}, caption theme {caption_theme + 1}")
    OUT.mkdir(exist_ok=True)
    work = OUT / f"work_{stamp}"
    work.mkdir(parents=True, exist_ok=True)

    # 1. script
    log("Writing script…")
    if args.queue and not args.offline:
        script = script_gen.online_script(cfg, history)
    elif not args.offline and not args.fact_id:
        script = episodes.prepare_script(cfg, history, persist=requested_upload)
    else:
        script = script_gen.get_script(cfg, history, offline=args.offline, fact_id=args.fact_id)
    log(f"Topic: {script['topic']} ({script['origin']}) – {script['title']}")
    if args.lang == "hi":
        log("Rewriting script as Hinglish…")
        script = hindi.localize(script, cfg)
        log(f"Hinglish title: {script['title']}")
    sentences = [s["text"] for s in script["sentences"]]
    cfg["cartoon"].update(creative.cartoon_settings(cfg, script))

    # 2. voice
    cfg = tts.select_profile(cfg, script.get("episode", {}).get("series_id") or script["topic"])
    if args.lang == "hi":
        cfg = hindi.apply_voice(cfg, args.voice_gender)
    log(f"Narrator: {cfg['voice'].get('profile_name', cfg['voice']['kokoro_voice'])}")
    log("Recording voiceover…")
    voice = tts.synthesize(sentences, cfg, work)
    total = voice["duration"] + 0.45
    script, voice = visual_beats.prepare(script, voice, total)
    cfg["cartoon"].update(creative.cartoon_settings(cfg, script))
    (work / "voice_timings.json").write_text(json.dumps(voice, default=str, indent=1), encoding="utf-8")
    total = voice["duration"] + 0.45
    log(f"Voice length: {voice['duration']:.1f}s")

    # 3. visuals
    log("Finding visuals…")
    durs = render.scene_durations(voice, total)
    script["description"] = shorts_playbook.ensure_keyword_lead(script)
    check = shorts_playbook.predict(script, durs, total)
    log(f"Shorts check: {check['status']} ({check['seconds']}s, {check['length_zone']})"
        + (f" - {'; '.join(check['risks'])}" if check["risks"] else ""))
    for note in check["notes"]:
        log(f"  tip: {note}")
    quality_blocked = check["status"] != "PASS"
    if quality_blocked and requested_upload:
        log("Upload blocked by Shorts quality gate; rendering an artifact for review only.")
    scenes = visuals.plan_visuals(script, durs, cfg, history, work, offline=args.offline,
                                  visual_seed=seed, template_id=template_id)
    scenes = render.direct_scenes(scenes, cfg, durs, [s.get("kind", "fact") for s in script["sentences"]])
    visual_check = visuals.assess_visuals(scenes, cfg)
    quality_blocked = quality_blocked or visual_check["status"] != "PASS"
    log(f"Visual check: {visual_check['status']}"
        + (f" - {'; '.join(visual_check['risks'])}" if visual_check["risks"] else ""))
    if visual_check["status"] != "PASS" and requested_upload:
        log("YouTube/Instagram upload blocked by visual quality gate; artifact will be saved for review.")

    # 4. music
    track = music.get_music(total, work, seed)

    # 5. captions
    ass = captions.build_ass(voice["words"], script.get("label", ""), cfg["channel"].get("handle", ""),
                             total, work / "captions.ass",
                             **{**creative.caption_options(cfg),
                                **({"font_name": hindi.CAPTION_FONT, "casing": "none"} if args.lang == "hi" else {})},
                             sentence_timings=voice["sentences"], script_sentences=script["sentences"],
                             end_overlay=creative.closing_line(cfg, script),
                             overlay_y=600 if cfg.get("cartoon", {}).get("enabled") else 1570,
                             overlay_seconds=cfg.get("engagement", {}).get("overlay_seconds", 2.2))

    # 6. render
    dest = QUEUE if args.queue else OUT
    dest.mkdir(exist_ok=True)
    out_path = dest / f"{stamp}_{slugify(script['topic'])}.mp4"
    render.render_video(scenes, durs, voice, track, ass, total, cfg, work, out_path,
                        style_seed=seed, template_id=template_id,
                        show_end_logo=cfg.get("visuals", {}).get("show_end_logo", False))
    log(f"Video ready: {out_path.name} ({out_path.stat().st_size / 1e6:.1f} MB, {total:.1f}s)")
    effects.apply(out_path, script, total, cfg, work, seed=seed)
    cover = render.extract_cover(out_path, at=min(1.5, total / 2))

    credits = [m.get("credit", "") for m in scenes if m["kind"] in ("video", "image")]
    meta = upload.build_metadata(script, cfg, credits)
    meta["related_video_suggestion"] = shorts_playbook.related_video_suggestion(script, history)
    meta["cover"] = cover.name if cover else None
    discovery.write_pack(out_path, meta)
    artifact = {"meta": meta, "script": script, "quality_checks": {"shorts": check, "visuals": visual_check},
                "production": creative.production_record(cfg, script),
                "scene_durations": durs, "seconds": total, "voice_profile": voice.get("voice_profile"),
                "media": [{k: str(v) if k == "path" else v for k, v in m.items()} for m in scenes]}
    master_check = production_review.build_review(out_path, artifact, cfg, work)
    artifact["quality_checks"]["master"] = master_check
    quality_blocked = quality_blocked or master_check["status"] != "PASS"
    (dest / f"{out_path.stem}.json").write_text(json.dumps(artifact, indent=1, ensure_ascii=False), encoding="utf-8")
    # A rejected queue item belongs with review artifacts, not in the posting queue.
    if args.queue and quality_blocked:
        for file in [out_path] + [out_path.with_suffix(suffix) for suffix in
                                 (".json", ".jpg", ".contact.jpg", ".review.md", ".validation.json", ".posting.md")]:
            if file.exists():
                shutil.move(str(file), OUT / file.name)
        log("Quality checks need review; video saved in out/ instead of the posting queue.")
        if not args.keep_work:
            shutil.rmtree(work, ignore_errors=True)
        return

    # 7. upload
    entry = {"date": time.strftime("%Y-%m-%d %H:%M"), "topic": script["topic"], "title": meta["title"],
             "origin": script["origin"], "file": out_path.name, "video_id": None, "ig_id": None,
             "source_url": script.get("source_url", ""), "quality_score": script.get("quality_score")}
    entry["creative_id"] = creative_id
    entry["lang"] = args.lang
    entry["style_recipe"] = cfg.get("creative", {}).get("recipe")
    entry["discussion_question"] = meta.get("pinned_comment", "")
    entry["discovery"] = {"hashtags": meta["hashtags"],
                          "trend_terms": [t["term"] for t in meta["engagement_plan"]["matched_trends"]],
                          "mentions": meta["engagement_plan"]["mentions"],
                          "music_style": track.get("style", "supplied track"), "music_bpm": track.get("bpm")}
    entry["shorts_check"] = check["status"]
    entry["seconds"] = check["seconds"]
    entry["category"] = script.get("category", "")
    entry["format"] = script.get("format", "")
    entry["hook_type"] = script.get("hook_type", "")
    entry["title_style"] = script.get("title_style", "")
    entry["viewer_outcome"] = script.get("viewer_outcome", "")
    entry["upload_blocked"] = quality_blocked
    entry["generation_run"] = os.environ.get("TECHPOP_GENERATION_RUN")
    entry["visual_check"] = visual_check["status"]
    entry["block_reasons"] = (check.get("risks") or []) + visual_check["risks"]         + [str(r) for r in (master_check.get("risks") or master_check.get("issues") or [])]
    if script.get("episode"):
        entry["episode"] = script["episode"]
    if args.queue:
        entry["queued"] = True
    want_upload = requested_upload and not quality_blocked
    failed = False
    if requested_upload or args.queue:
        history["videos"].append(entry)
        save_history(history)
    if want_upload:
        if not upload.credentials_present():
            log("YouTube secrets missing – skipping YouTube upload.")
            entry["upload_error"] = "YouTube upload credentials missing"
            failed = True
        else:
            log("Uploading to YouTube…")
            try:
                vid = upload.upload_video(out_path, meta, cfg)
                entry["video_id"] = vid
                if meta.get("publish_at"):  # deferred by the daily post cap
                    entry["publish_at"] = meta["publish_at"]
                save_history(history)
                if args.lang == "en":  # Hindi edition never advances the English series
                    episodes.mark_published(script, video_id=vid)
                log(f"Published: https://youtube.com/shorts/{vid}")
            except Exception as e:  # noqa: BLE001
                entry["upload_error"] = str(e)[:300]
                log(f"YouTube upload failed: {e}")
                failed = True
        if cfg.get("instagram", {}).get("enabled") and upload.instagram_present():
            log("Uploading to Instagram Reels…")
            try:
                entry["ig_id"] = upload.upload_instagram(out_path, meta, cfg)
                save_history(history)
                if args.lang == "en":  # Hindi edition never advances the English series
                    episodes.mark_published(script, ig_id=entry["ig_id"])
                log(f"Instagram Reel published (id {entry['ig_id']})")
            except Exception as e:  # noqa: BLE001
                entry["ig_error"] = str(e)[:300]
                log(f"Instagram upload failed: {e}")
                failed = True
        elif cfg.get("instagram", {}).get("enabled"):
            entry["ig_error"] = "Missing credentials: " + ", ".join(upload.instagram_missing())
            log(f"Instagram secrets missing ({', '.join(upload.instagram_missing())}) – skipping Instagram.")

    # Preview renders must not rotate the live calendar or mark a topic used.
    if requested_upload or args.queue:
        save_history(history)
        if args.lang == "en":  # Hindi edition never advances the English series
            episodes.mark_published(script, entry.get("video_id"), entry.get("ig_id"))
    if not args.keep_work:
        shutil.rmtree(work, ignore_errors=True)
    if want_upload:
        from .cleanup import after_upload
        after_upload(history, cfg)
    if requested_upload and quality_blocked:
        sys.exit(2)  # daily runner may try a different topic; nothing was uploaded
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
