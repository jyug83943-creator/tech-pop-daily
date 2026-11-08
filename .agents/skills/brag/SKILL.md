---
name: brag
description: Direct, animate, render and polish Tech Pop Daily Shorts in this project using its Python/FFmpeg pipeline. Use for sharper videos, shot planning, caption polish, animation and transitions, or reviewing a local render.
---

# Brag: Tech Pop video craft

Make a source-backed technology story feel deliberate: clear focal subjects, readable type, motivated cuts and measured sound. Work from the repository root. The user's latest direction requires full-screen animated visuals and the complete creative package in every new render.

## Project context

- Tech Pop Daily / @TechPopDaily; vertical archival tech-history Shorts and Reels.
- Existing stack: Python, Pillow, FFmpeg, Kokoro. Reuse it for footage and captions; use another engine only when the actual brief needs it.
- `README.md`, `config.yaml`, and `src/shorts_playbook.py` hold the current workflow and editorial checks. Read relevant source before changing its behavior.
- Use real credited footage for historical evidence. Generated atmosphere, if requested, must not be presented as historical footage. Claims need source support.

## Direct the edit

Resolve the story from supplied material and project context. Ask only for missing choices that materially affect the video. Choose one visual direction for each film. A useful default is crisp documentary: navy, white and yellow, one hero object, subtle push/pull, clean cuts, voice-led timing.

Keep `visuals.fullscreen`, `visuals.animated_edit`, `cartoon.enabled` and `review.enforce_creative_package` enabled unless the user changes that request. Full-screen source imagery fills 9:16 without stretching; crop intentionally and keep the meaningful evidence visible. Push/pull and camera movement, fade rhythm, focus/impact effects, cartoon animation, captions and sound are shared defaults. Explicit per-shot choices override the shot defaults; the reviewer still checks the complete video package.

Reuse `src/creative.py` and `assets/creative_presets.json`. `python -m src.creative presets` lists the three styles. `python -m src.creative init assets/my-short.json --topic "Computer mouse" --preset playful-tech` creates a draft without overwriting another plan or inventing narration. Use [reusable-production.md](references/reusable-production.md) for overrides, topic props and review evidence.

For the user's high-level style changes, select a complete art direction:
bold editorial (`kinetic-tech`), museum documentary (`cinematic-tech`), or
comic explainer (`playful-tech`). Their composition, casing, title treatment,
transition family and character staging differ. Keep those choices coherent
within a reel. Compare the same timed story across styles when reviewing a
redesign; a new palette alone does not establish a different art direction.

Write beats with narration, visual/source, on-screen emphasis, camera intent, transition and effect. Distinguish footage showing the actual event from an illustrative shot. A late reveal should pay off the opening rather than introduce an unrelated CTA.

Apply the user's recurring Shorts direction in every new video: an immediate source-backed hook, filler-free writing, purposeful visual beats about every 1.5–3 seconds, short speech-timed captions, voice-led sound and a connected payoff. Allow evidence enough reading time. Use the shared preset's `editing` and `captions` recipes through `src.creative`; automatic and storyboard renders must resolve the same settings. Every style includes the animation/audio package. Reuse relevant editing skills; unrelated app skills do not improve every film automatically.

For actual controls, supported shot fields and production examples, read [motion-and-transitions.md](references/motion-and-transitions.md). For the external catalog and selected primary guidance, read [sources.md](references/sources.md) when evaluating another tool.

The supplied [cartoon-audio-short](../cartoon-audio-short/SKILL.md) is integrated and enabled: real archival imagery stays visible alongside animated characters and 3D props, followed by captions. Use it for the cartoon engine and voice-preserving sound mix. Read [growth-workflow.md](references/growth-workflow.md) when applying the user's Shorts growth articles or planning measured experiments.

## Build and review

The user's newer direction makes humor a signature and changes the coordinated
style for every reel. Keep `creative.vary_each_reel` enabled: `src.creative.for_reel`
rotates bundled fonts, colors, caption entrances/patterns, transition order,
cartoon styling and narrator without consecutive ingredient repeats. Preserve one
coherent package within each reel. Full-screen source imagery replaces repeated
blurred cards; the default effect is clean except for one reveal accent.
Use device-specific humor, never invented factual punchlines. The 1,000-style
catalog is a design library, not 1,000 researched topics or performance winners.
The 64-topic bank contains research leads; validate them from fetched sources.
Run `python -m src.editing_check` after changing transitions and `python -m
src.cloud_check` after changing the cartoon engine.

Source media from Wikimedia Commons (photos and footage, no API key) and NASA archival collections. Use `python -m src.media_library fetch "<specific subject>" --photos 3 --videos 1` to cache licensed assets, or `seed <sources.json> --subject "<topic>"` for existing researched sources. The pipeline searches the local library first, including offline renders. Pexels is optional if an existing key is configured; do not assume new keys are available. Preserve source credits and distinguish stock illustration from historical evidence.

- Existing researched storyboard: `python -m src.storyboard assets/apollo_storyboard.json --render-only` uses cached sources and matching narration. Without `--render-only`, it downloads assets.
- New preview from the pipeline: `python -m src.main --no-upload --keep-work`. Online research requires configured services. `--offline --fact-id first-mouse` tests the engine without research calls, but emoji placeholders will fail the visual publishing gate.
- New archival edit: create a uniquely named JSON plan following `assets/apollo_storyboard.json`. Retain credits, source pages, licenses and exact video in-points. A new name is required after narration changes because cached voice must match.
- Review an existing master: `python -m src.production_review out/<name>.json`. This produces `.contact.jpg`, `.review.md` and `.validation.json` without uploading or changing posting history.
- Inspect the contact sheet, then watch the full master: first second, every cut, caption sync, object edges, small text, card collisions, source relevance and ending. Technical PASS does not certify factual accuracy or appearance.
- After pipeline changes: `python -m unittest discover -s tests -v`, `python -m src.review`, and `python -c "import src.main"`. Run the skill validator when changing this skill.

Deliver the MP4, contact sheet and a concise account of actual checks and remaining issues. Keep publication separate from previews; publish only when the user requests it. Avoid changing unrelated schedules, tokens, account settings or old renders.
