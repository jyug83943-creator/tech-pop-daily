"""Builds the final 1080x1920 Short with ffmpeg."""
import json
import random
import math
import re

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .creative import XFADE_TRANSITIONS
from .common import ASSETS, FONTS, ffprobe_duration, find_emoji_font, log, run

W, H, FPS = 1080, 1920, 30
PALETTES = [
    ("0x2a0a5e", "0xff3d8b"), ("0x0b1d51", "0x13c2e8"), ("0x3a0b2e", "0xff9f1c"),
    ("0x0d3b2e", "0x2bd67b"), ("0x1b0b3a", "0x8a5cff"), ("0x401010", "0xff5e3a"),
    ("0x071a2b", "0x00e5ff"), ("0x241005", "0xffd000"), ("0x071f18", "0x39ff88"),
    ("0x210826", "0xf45bff"),
]
X264 = ["-c:v", "libx264", "-preset", "fast", "-crf", "15", "-pix_fmt", "yuv420p", "-r", str(FPS), "-g", str(FPS),
        "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]


def _probe_size(path):
    try:
        from imageio_ffmpeg import read_frames
        frames = read_frames(str(path), pix_fmt="rgb24")
        meta = next(frames)
        frames.close()
        w, h = meta["size"]
        return int(w), int(h)
    except Exception:  # noqa: BLE001
        return 1080, 1920


def emoji_png(emoji, out_path, size=470):
    font_path = find_emoji_font()
    if not font_path:
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        img.save(out_path)
        return out_path
    font = ImageFont.truetype(str(font_path), 109)
    canvas = Image.new("RGBA", (220, 220), (0, 0, 0, 0))
    ImageDraw.Draw(canvas).text((20, 20), emoji, font=font, embedded_color=True)
    bbox = canvas.getbbox()
    if not bbox:
        ImageDraw.Draw(canvas).text((20, 20), "✨", font=font, embedded_color=True)
        bbox = canvas.getbbox() or (0, 0, 220, 220)
    em = canvas.crop(bbox)
    scale = size / max(em.size)
    em = em.resize((int(em.size[0] * scale), int(em.size[1] * scale)), Image.LANCZOS)
    pad = 90
    out = Image.new("RGBA", (em.size[0] + 2 * pad, em.size[1] + 2 * pad), (0, 0, 0, 0))
    glow = Image.new("RGBA", out.size, (0, 0, 0, 0))
    alpha = em.split()[3]
    glow_layer = Image.new("RGBA", em.size, (255, 255, 255, 150))
    glow.paste(glow_layer, (pad, pad), alpha)
    glow = glow.filter(ImageFilter.GaussianBlur(34))
    shadow = Image.new("RGBA", out.size, (0, 0, 0, 0))
    shadow.paste(Image.new("RGBA", em.size, (0, 0, 0, 120)), (pad, pad + 26), alpha)
    shadow = shadow.filter(ImageFilter.GaussianBlur(18))
    out.alpha_composite(glow)
    out.alpha_composite(shadow)
    out.alpha_composite(em, (pad, pad))
    out.save(out_path)
    return out_path


def direct_scenes(scenes, cfg, durations=None, beats=None):
    """Give every new edit motion, a transition rhythm and one visual accent.

    Explicit storyboard choices win. Return copies so callers retain their inputs.
    With shot durations the director also paces the flow: a stronger eased push on
    the hook, a punch-in on shots that would otherwise sit still for 2.6 s+, an
    occasional sideways drift, and shorter transitions on quick shots.
    With `beats` (the sentence kinds: fact, humor, cta) the cut follows the story: a hard
    cut and punch-in with the impact accent on the joke, and a soft dissolve into the call to action.
    """
    settings = cfg.get("visuals", {})
    from .creative import configure
    edit = configure(cfg)["editing"]
    animated = settings.get("animated_edit", True)
    directed = []
    count = len(scenes)
    last = None
    beats = list(beats or [])
    humor_at = next((i for i, k in enumerate(beats[:count]) if k == "humor"), None)
    for i, source in enumerate(scenes):
        media = dict(source)
        beat = beats[i] if i < len(beats) else "fact"
        dur = durations[i] if durations and i < len(durations) else None
        if settings.get("documentary_layout") and media["kind"] in ("image", "video"):
            media["preserve_frame"] = True
        if settings.get("fullscreen") and media["kind"] in ("image", "video"):
            media.update(fullscreen=True, preserve_frame=False)
        fade_every = edit["fade_every"]
        cycle = edit["transition_cycle"]
        transition = (cycle[(i - 1) % len(cycle)] if animated and i > 0 and cycle else
                      "fade-in" if animated and fade_every and i > 0 and i % fade_every == 0 else "cut")
        if animated and i > 0 and beat == "humor":
            transition = "cut"  # comedic timing needs a hard cut
        elif animated and i > 0 and beat == "cta":
            transition = "dissolve"
        media.setdefault("transition", transition)
        quick = animated and dur is not None and dur < 1.4
        media.setdefault("transition_seconds", min(edit["transition_seconds"], .12) if quick else edit["transition_seconds"])
        if media["kind"] in ("image", "video"):
            motion = ("push" if i % 2 == 0 else "pull") if animated else "hold"
            curve = edit["camera_curve"]
            boost = 0
            if animated and dur is not None:
                if i == 0:
                    motion, curve, boost = "push", "ease", .06  # hook: decisive move in the first second
                elif dur >= 2.6 and (i < count - 1 or dur >= 3.5) and last != "punch":
                    motion = "punch"
                elif i % 4 == 3 or (dur >= 2.6 and i < count - 1):
                    motion = "drift-left" if (i // 2) % 2 == 0 else "drift-right"
            if animated and beat == "humor" and i > 0:
                motion = "drift-right" if last == "punch" else "punch"
            media.setdefault("motion", motion)
            last = media["motion"]
            amount = max(edit["zoom_amount"], boost)
            media.setdefault("zoom_amount", min(amount, .025) if media.get("preserve_frame") else amount)
            media.setdefault("motion_curve", curve)
            accent = humor_at if humor_at is not None else max(0, count - 2)
            media.setdefault("effect", "impact" if animated and i == accent else "none")
        directed.append(media)
    return directed


CAMERA_MOTIONS = ("push", "pull", "hold", "punch", "drift-left", "drift-right")


def _camera_progress(media, frames):
    curve = media.get("motion_curve", "linear")
    if curve not in ("linear", "ease"):
        raise ValueError("motion_curve must be linear or ease")
    progress = f"min(on/{max(1, frames - 1)},1)"
    return f"(0.5-0.5*cos(PI*{progress}))" if curve == "ease" else progress


def camera_zoom(media, frames, fallback=.04):
    """Shared frame-timed camera curve for photos and footage; hold adds no zoom.

    punch: a six-frame snap-in at mid-shot, a pattern interrupt for long shots.
    drift-*: constant slight zoom while camera_pan travels across the frame.
    """
    motion = media.get("motion", "push")
    if motion not in CAMERA_MOTIONS:
        raise ValueError(f"Unsupported camera motion: {motion}")
    amount = media.get("zoom_amount", fallback)
    if (isinstance(amount, bool) or not isinstance(amount, (int, float))
            or not math.isfinite(amount) or not 0 <= amount <= .12):
        raise ValueError("zoom_amount must be a number between 0 and 0.12")
    progress = _camera_progress(media, frames)
    if motion == "punch":
        start = max(0, frames // 2 - 3)
        snap = f"min(max((on-{start})/6,0),1)"
        return f"1+{max(amount, .05):.4f}*(0.5-0.5*cos(PI*{snap}))"
    if motion.startswith("drift"):
        return f"1+{max(amount, .06):.4f}"
    return {"push": f"1+{amount:.4f}*{progress}",
            "pull": f"1+{amount:.4f}*(1-{progress})", "hold": "1"}[motion]


def camera_pan(media, frames):
    """Horizontal zoompan x expression for drift motions; None keeps the frame centred."""
    motion = media.get("motion", "push")
    if motion not in ("drift-left", "drift-right"):
        return None
    progress = _camera_progress(media, frames)
    travel = progress if motion == "drift-left" else f"(1-{progress})"
    return f"(iw-iw/zoom)*{travel}"


def render_scene(media, dur, idx, workdir, style_seed=0, template_id=0):
    out = workdir / f"scene_{idx:02d}.mp4"
    d = f"{dur:.3f}"
    rng = random.Random(style_seed + idx * 1009)
    fade_out = max(0.0, dur - 0.14)
    # Mix smooth transitions with retention-friendly hard cuts. A full video no
    # longer feels like one repeated slideshow transition.
    # Each template gets its own editing rhythm: punchy cuts, soft fades,
    # alternating beats, or a mixed editorial cadence.
    transition = (template_id * 2 + idx) % 4
    if template_id == 0:
        transition = 0
    elif template_id == 1:
        transition = 2
    if "transition" in media:
        try:
            transition = ({"cut": 0, "fade-in": 1, "dip": 2, "slide-left": 0, "slide-right": 0, "dissolve": 0}
                          | dict.fromkeys(XFADE_TRANSITIONS, 0))[media["transition"]]
        except KeyError:
            raise ValueError(f"Unsupported transition: {media['transition']}") from None
    if transition == 0:
        scene_fade = ""  # hard cut / pattern interrupt
    elif transition == 1:
        scene_fade = f",fade=t=in:st=0:d=0.08"
    else:
        scene_fade = f",fade=t=in:st=0:d=0.12,fade=t=out:st={fade_out:.3f}:d=0.14"
    effects = {"none": "", "focus": ",vignette=PI/6",
               "impact": ",eq=contrast=1.06,drawbox=x=0:y=0:w=iw:h=ih:color=white@0.12:t=fill:enable='lt(t,0.067)'"}
    if media.get("effect", "none") not in effects:
        raise ValueError(f"Unsupported scene effect: {media['effect']}")
    scene_effect = effects[media.get("effect", "none")]
    if media["kind"] == "video":
        from .creative import crop_position
        focus_x, focus_y = crop_position(media.get("crop_position", (.5, .5)))
        src = media["path"]
        clip_dur = ffprobe_duration(src)
        w, h = _probe_size(src)
        # Archive reels can contain held frames. A small continuous push keeps
        # these beats alive without cropping the object out of its safe card.
        archive_motion = ""
        if (media.get("preserve_frame") or media.get("fullscreen") or "motion" in media):
            frames = max(1, round(dur * FPS))
            z = camera_zoom(media, frames, .025 if media.get("preserve_frame") else .04)
            if z != "1":
                pan = camera_pan(media, frames) or "iw/2-iw/zoom/2"
                archive_motion = (f",scale={W * 3}:{H * 3}:flags=lanczos,"
                                  f"zoompan=z='{z}':x='{pan}':y='ih/2-ih/zoom/2'"
                                  f":d=1:s={W}x{H}:fps={FPS}")
        pre = []
        if media.get("start") is not None:
            pre = ["-ss", f"{max(0.0, float(media['start'])):.2f}"]
        elif clip_dur > dur + 1.0:
            pre = ["-ss", f"{rng.uniform(0, min(clip_dur - dur - 0.5, 8)):.2f}"]
        if (w / max(h, 1) > 0.75 or media.get("preserve_frame")) and not media.get("fullscreen"):
            foreground = ("scale=980:700:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos"
                          if media.get("preserve_frame") else f"scale={W}:-2:flags=lanczos")
            foreground_y = "880-h/2" if media.get("preserve_frame") else "(H-h)/2-120"
            vf = (f"[0:v]fps={FPS},split[a][b];"
                  f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=28:3,eq=brightness=-0.12[bg];"
                  f"[b]{foreground}[fg];[bg][fg]overlay=(W-w)/2:{foreground_y},setpts=PTS-STARTPTS{archive_motion}{scene_effect}{scene_fade},setsar=1,format=yuv420p[v]")
            cmd = ["ffmpeg", "-y", "-v", "error", *pre, "-stream_loop", "-1", "-i", str(src), "-t", d,
                   "-filter_complex", vf, "-map", "[v]", "-an", *X264, str(out)]
        else:
            # Some packages use a subtle animated handheld/push movement while
            # others stay locked like clean documentary footage.
            if template_id in (0, 4) and not media.get("preserve_frame") and not media.get("fullscreen") and "motion" not in media:
                crop = (f"scale={int(W * 1.10)}:{int(H * 1.10)}:force_original_aspect_ratio=increase:flags=lanczos,"
                        f"crop={W}:{H}:x='(in_w-out_w)*(0.5+0.32*sin(n/43))':"
                        f"y='(in_h-out_h)*(0.5+0.22*cos(n/57))'")
            else:
                crop = (f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,"
                        f"crop={W}:{H}:x='(in_w-out_w)*{focus_x}':y='(in_h-out_h)*{focus_y}'")
            vf = (f"{crop},"
                  f"fps={FPS},eq=saturation={rng.uniform(1.03, 1.16):.2f}:contrast=1.04"
                  f",setpts=PTS-STARTPTS{archive_motion}{scene_effect}{scene_fade},setsar=1,format=yuv420p")
            cmd = ["ffmpeg", "-y", "-v", "error", *pre, "-stream_loop", "-1", "-i", str(src), "-t", d,
                   "-vf", vf, "-an", *X264, str(out)]
    elif media["kind"] == "image":
        frames = max(1, round(dur * FPS))
        # Prepared documentary cards already reserve room for the entire object.
        # A large camera push crops their edges back off the screen.
        zoom_amount = 0.04 if media.get("fullscreen") else 0.025 if media.get("preserve_frame") else rng.uniform(0.08, 0.12)
        rate = zoom_amount / max(frames, 1)
        zoom_in = rng.choice([True, True, False])
        z = f"min(1+{rate:.6f}*on,1+{zoom_amount:.3f})" if zoom_in else f"max(1+{zoom_amount:.3f}-{rate:.6f}*on,1)"
        directed_motion = media.get("motion")
        if directed_motion is not None:
            z = camera_zoom(media, frames, zoom_amount)
        motion = "center" if media.get("preserve_frame") or directed_motion else rng.choice(["center", "left", "right", "rise"])
        x = {"center": "iw/2-(iw/zoom/2)", "left": "(iw-iw/zoom)*on/{f}",
             "right": "(iw-iw/zoom)*(1-on/{f})", "rise": "iw/2-(iw/zoom/2)"}[motion].format(f=max(frames, 1))
        y = "(ih-ih/zoom)*(1-on/{})".format(max(frames, 1)) if motion == "rise" else "ih/2-(ih/zoom/2)"
        if directed_motion is not None:
            x = camera_pan(media, frames) or x
        vf = (f"scale={W * 3}:{H * 3}:flags=lanczos,zoompan=z='{z}':x='{x}':y='{y}'"
              f":d=1:s={W}x{H}:fps={FPS},eq=saturation={rng.uniform(1.02, 1.15):.2f}:contrast=1.04"
              f"{scene_effect}{scene_fade},setsar=1,format=yuv420p")
        cmd = ["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", str(FPS), "-i", str(media["path"]),
               "-t", d, "-vf", vf, "-an", *X264, str(out)]
    elif media["kind"] == "blank":  # plain animated brand gradient (used under the end-card logo)
        c0, c1 = PALETTES[(style_seed + idx * 3) % len(PALETTES)]
        grad = (f"gradients=s={W}x{H}:r={FPS}:c0={c0}:c1={c1}:x0=0:y0=0:x1={W}:y1={H}"
                f":nb_colors=2:speed=0.012:seed={idx * 7 + 3}:d={d}")
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", grad, "-t", d,
               "-vf", f"drawgrid=w=120:h=120:t=2:c=white@0.055,vignette=PI/4{scene_fade},setsar=1,format=yuv420p", "-an", *X264, str(out)]
    else:  # emoji on animated gradient
        c0, c1 = PALETTES[(style_seed + idx * 3) % len(PALETTES)]
        png = emoji_png(media.get("emoji", "✨"), workdir / f"emoji_{idx}.png")
        grad = (f"gradients=s={W}x{H}:r={FPS}:c0={c0}:c1={c1}:x0=0:y0=0:x1={W}:y1={H}"
                f":nb_colors=2:speed=0.012:seed={idx * 7 + 3}:d={d}")
        phase = rng.uniform(0, 6.28)
        fc = ("[0:v]drawgrid=w=120:h=120:t=2:c=white@0.055,vignette=PI/4[bg];"
              "[1:v]format=rgba[em];"
              f"[bg][em]overlay=x=(W-w)/2+18*sin(2*PI*t/3+{phase:.2f}):"
              f"y=(H-h)/2-170+28*sin(2*PI*t/2.4+{phase:.2f}):shortest=1,"
              f"fade=t=in:st=0:d=0.12,fade=t=out:st={fade_out:.3f}:d=0.14,setsar=1,format=yuv420p[v]")
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", grad, "-loop", "1", "-framerate", str(FPS),
               "-i", str(png), "-t", d, "-filter_complex", fc, "-map", "[v]", "-an", *X264, str(out)]
    cmd[-1:-1] = ["-frames:v", str(max(1, round(dur * FPS)))]
    run(cmd)
    return out


def scene_durations(tts: dict, total: float):
    """Quantize cut boundaries once so independent encodes cannot accumulate drift."""
    if not tts.get("sentences") or not math.isfinite(total) or total <= 0:
        raise ValueError("A positive duration and sentence timings are required")
    starts = [0] + [round(max(0.0, s["start"] - 0.06) * FPS) for s in tts["sentences"][1:]]
    ends = starts[1:] + [math.ceil(total * FPS)]
    if any(end <= start for start, end in zip(starts, ends)):
        raise ValueError("Sentence timings must increase and fit inside the video")
    return [(end - start) / FPS for start, end in zip(starts, ends)]


def transition_parts(parts, scenes, durations, workdir):
    """Bring each new image over the previous shot's last frame without moving cuts.

    Transitions live inside incoming shots. Audio, captions and cartoon boundaries
    keep their original timing; no overlapping narration or black padding.
    """
    result = list(parts)
    for i in range(1, len(parts)):
        style = scenes[i].get("transition", "cut")
        if style not in ("slide-left", "slide-right", "dissolve", *XFADE_TRANSITIONS):
            continue
        seconds = scenes[i].get("transition_seconds", .18)
        if not isinstance(seconds, (int, float)) or not math.isfinite(seconds) or not .067 <= seconds <= .35:
            raise ValueError("transition_seconds must be between 0.067 and 0.35")
        seconds = min(seconds, max(1 / FPS, durations[i] - 1 / FPS))
        still = workdir / f"transition_{i:02d}.png"
        run(["ffmpeg", "-y", "-v", "error", "-sseof", str(-1 / FPS), "-i", str(parts[i - 1]),
             "-frames:v", "1", str(still)])
        hold = []
        if style in XFADE_TRANSITIONS:
            # xfade needs both inputs on one timebase; the held still outlasts the blend.
            norm = f"fps={FPS},settb=1/{FPS},format=yuv420p"
            filters = (f"[0:v]{norm}[a];[1:v]{norm}[b];"
                       f"[a][b]xfade=transition={XFADE_TRANSITIONS[style]}:duration={seconds:.6f}:offset=0,"
                       "format=yuv420p[v]")
            hold = ["-t", f"{seconds + .2:.3f}"]
        elif style == "dissolve":
            filters = (f"[1:v]format=rgba,fade=t=in:st=0:d={seconds:.6f}:alpha=1[incoming];"
                       "[0:v][incoming]overlay=0:0:shortest=1:format=auto,format=yuv420p[v]")
        else:
            sign = "" if style == "slide-left" else "-"
            x = f"{sign}W*(1-(0.5-0.5*cos(PI*min(t/{seconds:.6f},1))))"  # eased slide
            filters = f"[0:v][1:v]overlay=x='{x}':y=0:shortest=1:format=auto,format=yuv420p[v]"
        target = workdir / f"joined_{i:02d}.mp4"
        run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", str(FPS), *hold, "-i", str(still),
             "-i", str(parts[i]), "-filter_complex", filters, "-map", "[v]", "-an",
             "-frames:v", str(max(1, round(durations[i] * FPS))), *X264, str(target)])
        result[i] = target
    return result


def render_video(scenes, scene_durs, tts, music, ass_path, total, cfg, workdir, out_path,
                 style_seed=0, template_id=0, show_end_logo=True):
    from . import creative
    cfg = creative.configure(cfg)
    cfg["cartoon"].update(creative.cartoon_settings(cfg))
    if not scenes or len(scenes) != len(scene_durs):
        raise ValueError("Every scene must have a duration")
    if any(not math.isfinite(d) or d <= 0 for d in scene_durs):
        raise ValueError("Scene durations must be finite and positive")
    if abs(sum(scene_durs) - total) > 1 / FPS + 1e-6:
        raise ValueError("Scene durations do not cover the narration")
    log("Rendering scenes…")
    scenes = direct_scenes(scenes, cfg, scene_durs)
    parts = [render_scene(m, d, i, workdir, style_seed, template_id)
             for i, (m, d) in enumerate(zip(scenes, scene_durs))]
    parts = transition_parts(parts, scenes, scene_durs, workdir)
    lst = workdir / "scenes.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in parts))
    base = workdir / "base.mp4"
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst.name, "-c", "copy", base.name], cwd=workdir)

    log("Mixing voice, music and captions…")
    cartoon_enabled = cfg.get("cartoon", {}).get("enabled", False)
    cartoon_input = []
    cartoon_filter = "[v0b]null[vbase];"
    voice_path = tts["wav"]
    if cartoon_enabled:
        from . import cartoon, cartoon_audio
        overlay = cartoon.render(tts, total, workdir, options=cfg.get("cartoon", {}))
        cartoon_input = ["-i", str(overlay)]
        cartoon_filter = f"[5:v]settb=1/{FPS},setpts=N[toon];[v0b][toon]overlay=0:0:eof_action=repeat:format=auto[vbase];"
        voice_path, mix_gain, _ = cartoon_audio.build_mix(tts, music, total, workdir,
                                                        [m.get("transition", "cut") for m in scenes],
                                                        real_sfx=cfg.get("cartoon", {}).get("real_sfx", True))
    vol = float(cfg["music"].get("volume", 0.16))
    music_in = ["-i", str(music["path"])] if music.get("generated") else ["-stream_loop", "-1", "-i", str(music["path"])]
    T = f"{total:.3f}"
    t_end = max(0.0, tts["sentences"][-1]["start"] - 0.06)  # end card starts with the last sentence
    # FFmpeg filter arguments treat the colon in a Windows drive letter as an
    # option separator, even when the value is quoted.
    fonts_dir = str(FONTS).replace("\\", "/").replace(":", r"\:")
    grades = [
        "eq=contrast=1.12:saturation=1.18:brightness=-0.03,unsharp=5:5:0.65",  # punchy creator
        "eq=contrast=1.04:saturation=0.88:brightness=0.01,vignette=PI/5",       # cinematic editorial
        "eq=contrast=1.08:saturation=1.05,colorbalance=rs=.06:gs=.02:bs=-.04,drawbox=x=24:y=24:w=iw-48:h=ih-48:c=white@0.22:t=4",  # warm archive
        "hue=s=0,eq=contrast=1.25:brightness=-0.04,vignette=PI/4",              # monochrome documentary
        "eq=contrast=1.10:saturation=1.32,colorbalance=rs=.04:bs=.05,unsharp=7:7:0.8,drawgrid=w=180:h=180:t=1:c=white@0.035",  # neon tech
        "eq=contrast=0.98:saturation=0.72:brightness=0.03,drawbox=x=38:y=38:w=iw-76:h=ih-76:c=white@0.35:t=6",  # soft minimal
    ]
    bar_colors = ["0xFFE600", "0x4CFF6B", "0xFF9A35", "0xFFFFFF", "0xFF66E8", "0x56D9FF"]
    logo_x = ["(W-w)/2", "70", "W-w-70", "(W-w)/2", "70", "W-w-70"][template_id % 6]
    logo_y = ["610", "520", "520", "690", "600", "450"][template_id % 6]
    logo_width = [360, 280, 310, 390, 300, 250][template_id % 6]
    grade = creative.look_filter(cfg) or (
        "eq=contrast=1.04:saturation=1.02,unsharp=5:5:0.30:5:5:0"
        if cfg.get("visuals", {}).get("documentary_layout") else grades[template_id % len(grades)])
    recipe = cfg.get("creative", {}).get("recipe") or {}
    bar_color = ("0x" + creative.PALETTES[recipe["palette"] % len(creative.PALETTES)][0].lstrip("#")
                 if "palette" in recipe else bar_colors[template_id % 6])
    logo_enable = f"gte(t,{t_end:.2f})" if show_end_logo else "0"
    fc = (
        f"[0:v]settb=1/{FPS},setpts=N,{grade}[v0];"
        f"[4:v]scale={logo_width}:-1,format=rgba,fade=t=in:st={t_end:.2f}:d=0.3:alpha=1[bm];"
        f"[v0][bm]overlay=x={logo_x}:y={logo_y}:enable='{logo_enable}':shortest=1[v0b];"
        f"{cartoon_filter}[vbase]subtitles={ass_path.name}:fontsdir='{fonts_dir}'[v1];"
        f"[3:v]format=rgba[bar];"
        f"[v1][bar]overlay=x='-w+w*t/{T}':y=0:shortest=1,fps={FPS},format=yuv420p[v];"
    )
    audio_fc = (
        f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,apad,asplit=2[vo][key];"
        f"[2:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={vol:.3f},"
        f"afade=t=out:st={max(0.0, total - 1.5):.2f}:d=1.5[mu];"
        f"[mu][key]sidechaincompress=threshold=0.04:ratio=5:attack=20:release=400:makeup=1[duck];"
        f"[vo][duck]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,"
        f"aresample=48000[a]"
    )
    if cartoon_enabled:
        audio_fc = (f"[1:a]volume={mix_gain:.6f},alimiter=limit=0.75:level=false:latency=true,"
                    "aresample=48000[a]")
    fc += audio_fc
    run(["ffmpeg", "-y", "-v", "error",
         "-reinit_filter", "0", "-i", base.name, "-i", str(voice_path), *music_in,
         "-f", "lavfi", "-i", f"color=c={bar_color}:s={W}x10:r={FPS}",
         "-loop", "1", "-framerate", str(FPS), "-i", str(ASSETS / "brand_mark.png"),
         *cartoon_input,
         "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", T,
         "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-profile:v", "high", "-pix_fmt", "yuv420p",
         "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
         "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
         str(out_path)], cwd=workdir)
    limit_true_peak(out_path)
    return out_path


TRUE_PEAK_CEILING = -1.5  # dBTP aimed at when correcting
TRUE_PEAK_ACCEPT = -1.2   # dBTP; the master review blocks publishing above -1.0


def measure_true_peak(path):
    """True peak (dBTP) of the finished file's audio, measured like production_review does."""
    result = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0",
                  "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"])
    match = re.search(r'\{\s*"input_i".*?\}', result.stderr, re.S)
    if not match:
        raise RuntimeError("Could not measure export audio true peak")
    return float(json.loads(match.group(0))["input_tp"])


def limit_true_peak(path, tries=3):
    """Pull a hot export under the true-peak gate.

    The limiter works before AAC; the encoder can overshoot it by 2+ dB, so the only
    reliable check is on the finished file. Lower the audio gain and re-encode audio
    only (video is copied). Quiet files are left untouched. Returns the final dBTP.
    """
    peak = measure_true_peak(path)
    for _ in range(tries):
        if not math.isfinite(peak) or peak <= TRUE_PEAK_ACCEPT:
            return peak
        gain = TRUE_PEAK_CEILING - peak
        log(f"Audio true peak {peak:.2f} dBTP is too hot; lowering gain {gain:.2f} dB")
        tmp = path.with_name(f"{path.stem}.peak{path.suffix}")
        run(["ffmpeg", "-y", "-v", "error", "-i", str(path), "-map", "0:v", "-map", "0:a:0",
             "-c:v", "copy", "-af", f"volume={gain:.3f}dB", "-c:a", "aac", "-b:a", "192k",
             "-ar", "48000", "-movflags", "+faststart", str(tmp)])
        tmp.replace(path)
        peak = measure_true_peak(path)
    return peak


def extract_cover(video_path, at: float = 1.5):
    """Still of the first beat (label, first caption, hook picture) as <video>.jpg.

    Shorts show an auto frame in the feed; a custom image only appears on the channel page and in search,
    and an Instagram Reel can use it as the cover. Offline, best effort: returns None if ffmpeg fails.
    """
    cover = video_path.with_suffix(".jpg")
    try:
        run(["ffmpeg", "-y", "-v", "error", "-ss", f"{at:.2f}", "-i", str(video_path),
             "-frames:v", "1", "-vf", "scale=iw:ih:out_range=pc,format=yuvj420p", "-color_range", "pc",
             "-q:v", "2", str(cover)])
    except Exception as e:  # noqa: BLE001
        log(f"  cover frame skipped: {e}")
        return None
    return cover if cover.exists() else None
