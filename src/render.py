"""Builds the final 1080x1920 Short with ffmpeg."""
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .common import ASSETS, FONTS, ffprobe_duration, find_emoji_font, log, run

W, H, FPS = 1080, 1920, 30
PALETTES = [
    ("0x2a0a5e", "0xff3d8b"), ("0x0b1d51", "0x13c2e8"), ("0x3a0b2e", "0xff9f1c"),
    ("0x0d3b2e", "0x2bd67b"), ("0x1b0b3a", "0x8a5cff"), ("0x401010", "0xff5e3a"),
    ("0x071a2b", "0x00e5ff"), ("0x241005", "0xffd000"), ("0x071f18", "0x39ff88"),
    ("0x210826", "0xf45bff"),
]
X264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS), "-g", str(FPS)]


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


def render_scene(media, dur, idx, workdir, style_seed=0):
    out = workdir / f"scene_{idx:02d}.mp4"
    d = f"{dur:.3f}"
    rng = random.Random(style_seed + idx * 1009)
    fade_out = max(0.0, dur - 0.14)
    # Mix smooth transitions with retention-friendly hard cuts. A full video no
    # longer feels like one repeated slideshow transition.
    transition = (style_seed + idx) % 4
    if transition == 0:
        scene_fade = ""  # hard cut / pattern interrupt
    elif transition == 1:
        scene_fade = f",fade=t=in:st=0:d=0.08"
    else:
        scene_fade = f",fade=t=in:st=0:d=0.12,fade=t=out:st={fade_out:.3f}:d=0.14"
    if media["kind"] == "video":
        src = media["path"]
        clip_dur = ffprobe_duration(src)
        w, h = _probe_size(src)
        pre = []
        if clip_dur > dur + 1.0:
            pre = ["-ss", f"{random.uniform(0, min(clip_dur - dur - 0.5, 8)):.2f}"]
        if w / max(h, 1) > 0.75:  # landscape clip: blurred backdrop + full clip in the middle
            vf = (f"[0:v]fps={FPS},split[a][b];"
                  f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=28:3,eq=brightness=-0.12[bg];"
                  f"[b]scale={W}:-2:flags=lanczos[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2-120,setsar=1,format=yuv420p[v]")
            cmd = ["ffmpeg", "-y", "-v", "error", *pre, "-stream_loop", "-1", "-i", str(src), "-t", d,
                   "-filter_complex", vf, "-map", "[v]", "-an", *X264, str(out)]
        else:
            vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},"
                  f"fps={FPS},eq=saturation={rng.uniform(1.03, 1.16):.2f}:contrast=1.04"
                  f"{scene_fade},setsar=1,format=yuv420p")
            cmd = ["ffmpeg", "-y", "-v", "error", *pre, "-stream_loop", "-1", "-i", str(src), "-t", d,
                   "-vf", vf, "-an", *X264, str(out)]
    elif media["kind"] == "image":
        frames = int(dur * FPS) + 1
        zoom_amount = rng.uniform(0.08, 0.15)
        rate = zoom_amount / max(frames, 1)
        zoom_in = rng.choice([True, True, False])
        z = f"min(1+{rate:.6f}*on,1+{zoom_amount:.3f})" if zoom_in else f"max(1+{zoom_amount:.3f}-{rate:.6f}*on,1)"
        motion = rng.choice(["center", "left", "right", "rise"])
        x = {"center": "iw/2-(iw/zoom/2)", "left": "(iw-iw/zoom)*on/{f}",
             "right": "(iw-iw/zoom)*(1-on/{f})", "rise": "iw/2-(iw/zoom/2)"}[motion].format(f=max(frames, 1))
        y = "(ih-ih/zoom)*(1-on/{})".format(max(frames, 1)) if motion == "rise" else "ih/2-(ih/zoom/2)"
        vf = (f"scale={W * 2}:{H * 2},zoompan=z='{z}':x='{x}':y='{y}'"
              f":d=1:s={W}x{H}:fps={FPS},eq=saturation={rng.uniform(1.02, 1.15):.2f}:contrast=1.04"
              f"{scene_fade},setsar=1,format=yuv420p")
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
    run(cmd)
    return out


def scene_durations(tts: dict, total: float):
    starts = [0.0] + [max(0.0, s["start"] - 0.06) for s in tts["sentences"][1:]]
    ends = starts[1:] + [total]
    return [max(0.4, e - s) for s, e in zip(starts, ends)]


def render_video(scenes, scene_durs, tts, music, ass_path, total, cfg, workdir, out_path, style_seed=0):
    log("Rendering scenes…")
    parts = [render_scene(m, d, i, workdir, style_seed) for i, (m, d) in enumerate(zip(scenes, scene_durs))]
    lst = workdir / "scenes.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in parts))
    base = workdir / "base.mp4"
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst.name, "-c", "copy", base.name], cwd=workdir)

    log("Mixing voice, music and captions…")
    vol = float(cfg["music"].get("volume", 0.16))
    music_in = ["-i", str(music["path"])] if music.get("generated") else ["-stream_loop", "-1", "-i", str(music["path"])]
    T = f"{total:.3f}"
    t_end = max(0.0, tts["sentences"][-1]["start"] - 0.06)  # end card starts with the last sentence
    # FFmpeg filter arguments treat the colon in a Windows drive letter as an
    # option separator, even when the value is quoted.
    fonts_dir = str(FONTS).replace("\\", "/").replace(":", r"\:")
    fc = (
        f"[0:v]eq=contrast=1.05:saturation=1.12:brightness=-0.02[v0];"
        f"[4:v]scale=330:-1,format=rgba,fade=t=in:st={t_end:.2f}:d=0.3:alpha=1[bm];"
        f"[v0][bm]overlay=x=(W-w)/2:y=610:enable='gte(t,{t_end:.2f})':shortest=1[v0b];"
        f"[v0b]subtitles={ass_path.name}:fontsdir='{fonts_dir}'[v1];"
        f"[3:v]format=rgba[bar];"
        f"[v1][bar]overlay=x='-w+w*t/{T}':y=0:shortest=1,format=yuv420p[v];"
        f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,apad,asplit=2[vo][key];"
        f"[2:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={vol:.3f},"
        f"afade=t=out:st={max(0.0, total - 1.5):.2f}:d=1.5[mu];"
        f"[mu][key]sidechaincompress=threshold=0.04:ratio=5:attack=20:release=400:makeup=1[duck];"
        f"[vo][duck]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,"
        f"aresample=48000[a]"
    )
    run(["ffmpeg", "-y", "-v", "error",
         "-i", base.name, "-i", str(tts["wav"]), *music_in,
         "-f", "lavfi", "-i", f"color=c=0xFFE600:s={W}x10:r={FPS}",
         "-loop", "1", "-framerate", str(FPS), "-i", str(ASSETS / "brand_mark.png"),
         "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", T,
         "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-profile:v", "high", "-pix_fmt", "yuv420p",
         "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
         str(out_path)], cwd=workdir)
    return out_path
