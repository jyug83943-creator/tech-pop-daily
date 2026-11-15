"""Orchestrator: concept -> storyboard -> voices -> keyframes -> motion -> SFX -> final mp4.

Every artefact is cached in the work dir, so a crashed or edited run resumes without re-paying for API calls.
Delete a file to regenerate just that asset.
"""
import json
from pathlib import Path

from ..common import ROOT, OUT, load_config, log, slugify
from . import assemble, prompts, storyboard
from .providers import pick, run_ff, read_wav, size_for
from .schema import validate

BIBLE = ROOT / "assets" / "anim" / "style_bible.json"


def load_bible(path=None):
    return json.loads(Path(path or BIBLE).read_text(encoding="utf-8"))


def _once(path, make):
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        make(path)
    return path


def last_frame(clip, out):
    run_ff("-sseof", "-0.2", "-i", clip, "-frames:v", 1, "-update", 1, out)


def _load_or_generate(concept, storyboard_path, work, cfg, ask):
    if storyboard_path:
        sb = json.loads(Path(storyboard_path).read_text(encoding="utf-8"))
        errs = validate(sb)
        if errs:
            raise ValueError("storyboard invalid:\n" + "\n".join(errs))
        work = Path(work or OUT / "anim" / slugify(sb["title"]))
        work.mkdir(parents=True, exist_ok=True)
        return sb, work
    work = Path(work or OUT / "anim" / slugify(concept))
    work.mkdir(parents=True, exist_ok=True)
    cached = work / "storyboard.json"
    if cached.exists():
        sb = json.loads(cached.read_text(encoding="utf-8"))
        if not validate(sb):
            return sb, work
    return storyboard.generate(concept, cfg or load_config(), ask=ask), work


def run(concept=None, storyboard_path=None, work=None, dry_run=False, sheets=False, cfg=None, ask=None,
        bible_path=None, voices=None):
    bible = load_bible(bible_path)
    providers = pick(dry_run, voices)
    log(f"Provider: {providers.name}")
    size = size_for(bible["aspect"])
    seed = bible["seed"]
    sb, work = _load_or_generate(concept, storyboard_path, work, cfg, ask)
    shots, cast = sb["shots"], sb["cast"]
    voice_hint = {c["id"]: c["voice_hint"] for c in cast}
    voice_hint["narrator"] = "narrator"

    # 1. voices first: spoken length decides the real shot length
    voice_wavs, voice_durs = [], []
    for s in shots:
        wav = _once(work / f"voice_{s['shot_id']}.wav",
                    lambda p, s=s: providers.voice(s["narration_chunk"], voice_hint[s["speaker"]],
                                                   s.get("voice_emotion_tags"), p))
        data, sr = read_wav(wav)
        vd = len(data) / sr
        s["duration_seconds"] = round(max(s["duration_seconds"], vd + 0.25), 3)
        voice_wavs.append(wav)
        voice_durs.append(vd)
    t = 0.0
    for s in shots:
        s["timestamp_start"] = round(t, 3)
        t += s["duration_seconds"]
    total = t
    (work / "storyboard.json").write_text(json.dumps(sb, indent=2), encoding="utf-8")
    log(f"{len(shots)} shots, {total:.1f}s")

    # 2. optional character model sheets (turnaround + expression matrix) for LoRA training / manual review
    if sheets:
        for c in cast:
            folder = work / "sheets" / c["id"]
            folder.mkdir(parents=True, exist_ok=True)
            for name, pr in {**prompts.turnaround_prompts(bible, c), **prompts.expression_prompts(bible, c)}.items():
                _once(folder / f"{slugify(name)}.png",
                      lambda p, pr=pr: providers.image(pr, bible["negative_prompt"], seed, p, size,
                                                       lora=bible.get("lora")))

    # 3. keyframe + motion per shot (sequential: continuing shots start from the previous clip's last frame)
    clips, prev = [], None
    for i, s in enumerate(shots):
        key = work / f"key_{s['shot_id']}.png"
        if i and s.get("continues_previous") and prev:
            _once(key, lambda p, prev=prev: last_frame(prev, p))
        else:
            kp = prompts.keyframe_prompt(bible, cast, s)
            _once(key, lambda p, kp=kp: providers.image(kp, bible["negative_prompt"], seed, p, size,
                                                        lora=bible.get("lora")))
        clip = _once(work / f"clip_{s['shot_id']}.mp4",
                     lambda p, s=s, key=key: providers.video(key, prompts.motion_prompt(s),
                                                             s["duration_seconds"] + 0.6, p, size,
                                                             negative=bible["i2v_negative_prompt"],
                                                             camera=s["camera_motion"]))
        clips.append(clip)
        prev = clip

    # 4. foley + ambient
    events = []
    for s in shots:
        for j, fx in enumerate(s.get("sound_fx_cues") or []):
            wav = _once(work / f"sfx_{s['shot_id']}_{j}.wav", lambda p, fx=fx: providers.sfx(fx["prompt"], 1.5, p))
            events.append((s["timestamp_start"] + fx["at_seconds"], wav))
    bed = None
    if sb.get("ambient_bed"):
        bed = _once(work / "bed.wav", lambda p: providers.sfx(sb["ambient_bed"], 12, p))

    # 5. assemble
    segs, ov = assemble.prep_segments(shots, clips, work, bible["aspect"])
    assemble.join_video(shots, segs, ov, work / "video_nocap.mp4")
    assemble.mix_audio(shots, voice_wavs, events, bed, total, work / "mix.wav")
    assemble.write_captions(shots, voice_durs, work / "captions.ass", bible["aspect"])
    final = work / "final.mp4"
    assemble.mux(work / "video_nocap.mp4", work / "mix.wav", "captions.ass", final, work)
    log(f"Done: {final}")
    return final
