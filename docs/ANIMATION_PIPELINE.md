# AI-directed 2D animation pipeline

Code: `src/animpipe/`. Schema: `assets/anim/storyboard.schema.json`. Style lock: `assets/anim/style_bible.json`.
Tests: `python -m unittest discover -s tests -p "test_animpipe.py" -v`.

```
python -m src.animpipe "why phones get warm" --dry-run      # offline, placeholder art and voice
python -m src.animpipe "why phones get warm"                # live: needs GEMINI_API_KEY, FAL_KEY, ELEVENLABS_API_KEY
python -m src.animpipe --storyboard assets/anim/example_storyboard.json --work out/anim/demo
python -m src.animpipe "<concept>" --sheets                 # also render turnaround + expression sheets
```

Without `FAL_KEY` and `ELEVENLABS_API_KEY` it falls back to dry-run. Verified: dry-run renders a 1080x1920 mp4
whose length equals the storyboard timeline, with word-timed captions.

## 1. Architecture

```
concept
  -> [1 Storyboard]   Gemini, JSON schema + validator + error-feedback retry     storyboard.py, schema.py
  -> [2 Voice]        ElevenLabs v3 per shot; spoken length sets real shot length providers.py
  -> [3 Keyframes]    Flux-LoRA (fal) with the style bible, fixed seed            prompts.py
  -> [4 Motion]       Kling image-to-video (fal), from the keyframe               providers.py
        continues_previous shots start from the previous clip's LAST FRAME (no re-draw = no drift)
  -> [5 SFX + bed]    ElevenLabs sound generation                                 providers.py
  -> [6 Assemble]     ffmpeg xfade chain + numpy mix + ASS captions               assemble.py
  -> final.mp4
```

| Stage | Default | Swap-in |
|---|---|---|
| Storyboard | Gemini (existing `script_gen.gemini_json`) | any LLM that returns the schema |
| Consistency | Flux-LoRA trained on a 15-30 image model sheet (`fal-ai/flux-lora`, env `ANIM_IMAGE_MODEL`) | Midjourney Niji `--cref/--sref`, IP-Adapter on SDXL/Illustrious |
| Motion | Kling 2.1 i2v (env `ANIM_VIDEO_MODEL`) | Runway Gen-3, AnimateDiff (local) |
| Voice/foley | ElevenLabs v3 (`[excited]` tags), sound-generation | any TTS that writes a wav |
| Assembly | Python + ffmpeg (no Remotion needed) | Remotion if you want React-driven captions |

Model ids drift between vendors; they are env-overridable and the live adapters are the only code that touches vendor APIs.
Live adapters are untested against the real services (no keys were available here). Expect to adjust payload
fields on first run.

Every artefact is cached in the work dir. A crash or storyboard edit resumes without re-paying. Delete a file to redo it.

## 2. Storyboard schema

Per shot: `shot_id`, `timestamp_start` (computed), `duration_seconds`, `beat`, `narration_chunk`, `speaker`,
`voice_emotion_tags`, `camera_motion`, `shot_size`, `characters`, `setting`, `character_action`, `expression_state`,
`visual_prompt_i2v`, `sound_fx_cues[{cue, at_seconds, prompt}]`, `transition`, `continues_previous`.
Top level: `title`, `logline`, `ambient_bed`, `cast[{id, name, look, voice_hint}]`, `shots`.

Enums are in `src/animpipe/schema.py`. `camera_motion`: static, pan_left, pan_right, truck_in, truck_out, push_in,
pull_out, whip_zoom, dutch_tilt, crane_up, orbit. `validate()` enforces: 1.5-4 s per shot, hook first and 3 s or
less, last shot payoff/loop, speakers and characters in the cast, sound cues inside their shot, unique ids.
Errors go back to the model (up to 3 drafts).

## 3. Consistency rules

**Keyframe formula** (`prompts.keyframe_prompt`):
`{style_prefix}, {lora_trigger}, {name: locked look}, {expression} expression, {action}, {shot size} shot, {setting}, {style_suffix}`

- The `look` sentence is written once per character and pasted verbatim into every shot. Never paraphrase it.
- One seed for the whole film (`style_bible.seed`). Change the prompt, not the seed.
- Train the LoRA on a model sheet: 4 turnaround views (`--sheets` renders them) + 10-expression matrix, plus 10 hand-picked
  full-body poses. Fix hands and outfit by hand before training; a LoRA copies every flaw.
- Palette hexes live in the bible; reuse the same hex words in prompts for backgrounds.
- Negative prompt (SDXL/Illustrious/Kling): `style_bible.negative_prompt` and `i2v_negative_prompt`. Flux has no negative
  prompt; it is ignored there, so keep the positive suffix strict ("flat two-tone cel shading").
- i2v prompt describes motion only. Identity words go in the keyframe, never in the motion prompt, or the model re-designs the face.
- Keep clips at 5 s, trim to 1.5-3 s. Long generations drift most late in the clip.
- Chain continuous action through `continues_previous`.
- If you use Midjourney instead: `--sref <style image> --cref <turnaround> --cw 100 --niji 6 --seed N`.

12 principles are injected by beat (`prompts.BEAT_DYNAMICS`): anticipation before escalation moves, squash and stretch
on payoff, overshoot on the twist, staging on the hook.

## 4. Orchestration

`pipeline.run()` order: voices first (spoken length lengthens a shot if needed, then `timestamp_start` is recomputed),
optional model sheets, keyframe+motion per shot, SFX, assembly. Transitions overlap the next shot (`cut` = one-frame
fade, `dissolve` 0.4 s, `whip` 0.18 s slide) and each clip is lengthened by its overlap, so the picture stays in step with the audio timeline.
Captions split narration into 3-word ALL-CAPS chunks, timed by character share of the voice clip (not forced alignment).

## 5. QA rubric (score each 0-2; ship at 8+ and no 0)

1. **Artifacts:** no melting lines, extra fingers or flicker at 100% on frames 0, mid and last of every clip.
2. **Pacing:** a new beat every 1.5-3 s; hook inside 3 s; no two neighbouring shots with the same camera move.
3. **Voice sync:** each line ends before its shot does; mouth or body accent lands on the stressed word; SFX hit on the action.
4. **Mobile readability:** view at 360 px wide; captions in the safe zone (above the bottom 400 px); subject fills a third of frame.
5. **Payoff and loop:** the last line answers the hook and the last frame matches the first.

Also check character identity across a contact sheet of all keyframes before paying for any video generation.
