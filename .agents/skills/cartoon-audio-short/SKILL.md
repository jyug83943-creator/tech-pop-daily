---
name: cartoon-audio-short
description: Use the user-supplied cartoon-short-kit to create animated characters, frame-timed gestures, 3D props and sound effects for Tech Pop Daily Shorts, either alongside archival footage or as a separately requested cartoon story.
---

# Cartoon audio short

The user supplied this kit and requested that its animation be used in every new Tech Pop Short. The original engine, soldier reference, audio script, setup/render/finish/timing/sheet tools and stills are preserved under `assets/cartoon-kit/`. The soldier example is a rendering reference, not verified history to publish.

## Use the actual integration

- `src/cartoon.py` prepares the kit's Pen/roman character library, motion helpers, painted textures and Three.js. `assets/cartoon-kit/tech/` adds an original tech host and an explicitly schematic animated device. The original `engine/main.js` is preserved for full-world adaptations.
- `config.yaml` enables cartoon animation and the motion/transition/effect package. `src/render.py` composites the transparent animation with sourced footage before captions. Preserve the real source records; an animated overlay must not become an archival source.
- The latest requested default is full-screen 9:16 imagery with a larger animated host, not a small framed archive card. Reuse `src.creative` presets, topic-based props and storyboard crop controls. The automatic production reviewer verifies rendered evidence and blocks missing required features.
- Reuse each preset's camera/transition and caption recipes alongside its host palette. `motion: hold` keeps the camera still on images or footage while original footage action continues. Use `zoom_amount` for a deliberate per-shot camera override; preserve narration and the measured sound mix across styles.
- Existing narration and its sentence timings are enough to proceed. Do not restart the idea/intake stages when the project already supplies a script and voice. If starting a wholly new cartoon story without those, offer original ideas, verify factual claims, then obtain or generate the authorized narration.
- Match picture to narration. Use the kit's idle, blink, overshoot and camera helpers; cue reactions just before their phrase. Do not stretch, trim or accelerate a supplied voiceover.
- Cartoon shot designs now follow the same quantized cuts as the images. Reuse `src.creative.cartoon_settings` to select per-sentence props, poses, expressions and alternating host sides. A humor sentence gets a grin/temple reaction. Optional sentence `cartoon` overrides accept `prop`, `pose`, `expression` and `side`. Keep the same character identity within a reel; change its coordinated style on the next reel.
- The user subsequently requested animated captions through the growth articles, so retain the project's captions in this hybrid format. Avoid covering faces, sources or evidence with captions or CTA banners.

## Commands

Prerequisites: Python requirements, Node 22.6+, Playwright and Chromium. `npm install` and `npx playwright install chromium` prepare a new machine; the GitHub workflow installs its Linux browser dependencies. The project also recognizes an existing Windows global Playwright installation.

```bash
python -m src.cartoon out/work_apollo-brag-preview --stills
python -m src.cartoon out/work_apollo-brag-preview
python -m src.storyboard assets/apollo_brag_storyboard.json --render-only
python -m src.creative presets
python -m src.cartoon out/work_my-short --stills --prop mouse --preset playful-tech
```

Inspect and share `cartoon-look.jpg` before a long animation render. `cartoon.py` writes deterministic PNGs and a transparent MOV; matching frame timing and engine code permit reuse. The storyboard command exports the combined MP4 and review artifacts. New online/offline pipeline renders also use the cartoon layer by default.

`src/cartoon_audio.py` adapts the example's whoosh/reveal approach to the actual narration. The supplied archive omitted `mix.py`; the project provides it under `assets/cartoon-kit/tools/mix.py`. It sets music at half the voice's gated RMS, caps SFX at or below that level and below 0.7 of the voice peak, and uses one shared gain without ducking. Export applies a shared linear loudness adjustment and peak limiter. Inspect `cartoon-mix.levels.json` and the exported master's measurements.

Validate changed timing/audio logic, run the unit suite and `python -m src.review`, then inspect the final contact sheet and complete video. Provide the finished MP4, actual checks and remaining editorial concerns. Publication requires the user's publishing instruction.

For the original detailed brief and upstream sources, read [source-notes.md](references/source-notes.md). For this project's actual transition controls and growth workflow, use the [brag skill](../brag/SKILL.md).
