"""Stitch shot clips, voice, SFX and word-timed captions into the final mp4 with ffmpeg + numpy."""
from pathlib import Path

import numpy as np

from .providers import SR, run_ff, read_wav, write_wav, size_for

FPS = 24
# A "cut" is a one-frame fade: xfade needs constant-frame-rate inputs, and concat breaks that.
XFADE = {"cut": ("fade", round(1 / FPS, 4)), "dissolve": ("fade", 0.4), "whip": ("slideleft", 0.18)}


def overlaps(shots):
    """Seconds each shot overlaps the NEXT one. Cuts overlap 0. Timeline length stays sum(durations)."""
    return [XFADE.get(s.get("transition", "cut"), XFADE["cut"])[1] if i < len(shots) - 1 else 0.0
            for i, s in enumerate(shots)]


def prep_segments(shots, clips, work, aspect):
    w, h = size_for(aspect)
    ov = overlaps(shots)
    segs = []
    for s, clip, o in zip(shots, clips, ov):
        out = work / f"seg_{s['shot_id']}.mp4"
        run_ff("-stream_loop", -1, "-i", clip, "-t", f"{s['duration_seconds'] + o:.3f}", "-an", "-vf",
               f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={FPS},setsar=1,format=yuv420p",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", out)
        segs.append(out)
    return segs, ov


def join_video(shots, segs, ov, out):
    # normalise timebase on every input: xfade refuses mixed timebases (concat outputs 1/1000000)
    graph = [f"[{i}:v]setpts=PTS-STARTPTS,fps={FPS}[p{i}]" for i in range(len(segs))]
    acc, acc_len = "p0", shots[0]["duration_seconds"] + ov[0]
    for i in range(1, len(segs)):
        d, kind = ov[i - 1], XFADE.get(shots[i - 1].get("transition", "cut"), XFADE["cut"])[0]
        nxt = f"v{i}"
        graph.append(f"[{acc}][p{i}]xfade=transition={kind}:duration={d}:offset={acc_len - d:.3f}[{nxt}]")
        acc, acc_len = nxt, acc_len + shots[i]["duration_seconds"] + ov[i] - d
    args = []
    for p in segs:
        args += ["-i", p]
    if len(segs) == 1:
        run_ff(*args, "-c:v", "copy", out)
        return
    run_ff(*args, "-filter_complex", ";".join(graph), "-map", f"[{acc}]", "-c:v", "libx264",
           "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", out)


def mix_audio(shots, voice_wavs, sfx_events, bed_wav, total, out, lead=0.08):
    """sfx_events: list of (absolute_seconds, wav_path). Voice sits on top; bed is quiet."""
    n = int((total + 0.4) * SR)
    mix = np.zeros(n, dtype=np.float32)

    def put(clip, at, gain):
        a = int(at * SR)
        if a >= n:
            return
        clip = clip[: n - a] * gain
        mix[a:a + len(clip)] += clip

    if bed_wav:
        bed, _ = read_wav(bed_wav)
        if len(bed):
            mix += np.resize(bed, n) * 0.12
    for s, wav in zip(shots, voice_wavs):
        v, _ = read_wav(wav)
        put(v, s["timestamp_start"] + lead, 1.0)
    for at, wav in sfx_events:
        v, _ = read_wav(wav)
        put(v, at, 0.55)
    peak = float(np.max(np.abs(mix))) or 1.0
    write_wav(out, mix * (0.9 / peak if peak > 0.9 else 1.0))


def ass_time(t):
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def write_captions(shots, voice_durs, path, aspect, per_chunk=3, lead=0.08):
    """Word timing is spread across each voice clip by character count (no forced aligner needed)."""
    w, h = size_for(aspect)
    size, margin = (88, 430) if aspect == "9:16" else (60, 90)
    lines = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {w}", f"PlayResY: {h}", "",
             "[V4+ Styles]",
             "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,"
             "Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
             f"Style: Pop,Arial,{size},&H00FFFFFF,&H0000E0FF,&H00201010,&H80000000,1,0,0,0,100,100,0,0,1,6,2,2,60,60,{margin},1",
             "", "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]
    for s, vd in zip(shots, voice_durs):
        words = s["narration_chunk"].split()
        if not words:
            continue
        total_chars = sum(len(x) + 1 for x in words)
        t = s["timestamp_start"] + lead
        stamps = []
        for x in words:
            span = vd * (len(x) + 1) / total_chars
            stamps.append((t, t + span))
            t += span
        for i in range(0, len(words), per_chunk):
            grp = words[i:i + per_chunk]
            a, b = stamps[i][0], stamps[min(i + per_chunk, len(words)) - 1][1]
            text = " ".join(grp).upper().replace("{", "").replace("}", "")
            lines.append(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Pop,,0,0,0,,{text}")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def mux(video, audio, captions_name, out, work):
    """Runs in `work` so the ass filter gets a plain relative path (Windows drive letters break filter syntax)."""
    run_ff("-i", Path(video).name, "-i", Path(audio).name, "-vf", f"ass={captions_name}",
           "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac",
           "-b:a", "192k", "-shortest", "-movflags", "+faststart", Path(out).name, cwd=work)
