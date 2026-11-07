---
name: brag
description: Direct, animate, render and polish Tech Pop Daily Shorts in this project using its Python/FFmpeg pipeline. Use for sharper videos, shot planning, caption polish, animation and transitions, or reviewing a local render.
---

# Brag: Tech Pop video craft

Make a source-backed technology story feel deliberate: clear focal subjects, readable type, motivated cuts and measured sound. Work from the repository root.

## Project context

- Tech Pop Daily / @TechPopDaily; vertical archival tech-history Shorts and Reels.
- Existing stack: Python, Pillow, FFmpeg, Kokoro. Reuse it for footage and captions; use another engine only when the actual brief needs it.
- `README.md`, `config.yaml`, and `src/shorts_playbook.py` hold the current workflow and editorial checks. Read relevant source before changing its behavior.
- Use real credited footage for historical evidence. Generated atmosphere, if requested, must not be presented as historical footage. Claims need source support.

## Direct the edit

Resolve the story from supplied material and project context. Ask only for missing choices that materially affect the video. Choose one visual direction for each film. A useful default is crisp documentary: navy, white and yellow, one hero object, subtle push/pull, clean cuts, voice-led timing.

The user wants animation, transitions and effects in every new video. Keep `visuals.animated_edit` enabled unless they request a static treatment. This automatically gives images push/pull motion, adds a fade rhythm, focus effects and a brief reveal accent; animated captions, cards and the progress bar complete the package. Explicit per-shot choices override defaults.

Write beats with narration, visual/source, on-screen emphasis, camera intent, transition and effect. Distinguish footage showing the actual event from an illustrative shot. A late reveal should pay off the opening rather than introduce an unrelated CTA.

For actual controls, supported shot fields and production examples, read [motion-and-transitions.md](references/motion-and-transitions.md). For the external catalog and selected primary guidance, read [sources.md](references/sources.md) when evaluating another tool.

## Build and review

Source media from Wikimedia Commons (photos and footage, no API key) and NASA archival collections. Use `python -m src.media_library fetch "<specific subject>" --photos 3 --videos 1` to cache licensed assets, or `seed <sources.json> --subject "<topic>"` for existing researched sources. The pipeline searches the local library first, including offline renders. Pexels is optional if an existing key is configured; do not assume new keys are available. Preserve source credits and distinguish stock illustration from historical evidence.

- Existing researched storyboard: `python -m src.storyboard assets/apollo_storyboard.json --render-only` uses cached sources and matching narration. Without `--render-only`, it downloads assets.
- New preview from the pipeline: `python -m src.main --no-upload --keep-work`. Online research requires configured services. `--offline --fact-id first-mouse` tests the engine without research calls, but emoji placeholders will fail the visual publishing gate.
- New archival edit: create a uniquely named JSON plan following `assets/apollo_storyboard.json`. Retain credits, source pages, licenses and exact video in-points. A new name is required after narration changes because cached voice must match.
- Review an existing master: `python -m src.production_review out/<name>.json`. This produces `.contact.jpg`, `.review.md` and `.validation.json` without uploading or changing posting history.
- Inspect the contact sheet, then watch the full master: first second, every cut, caption sync, object edges, small text, card collisions, source relevance and ending. Technical PASS does not certify factual accuracy or appearance.
- After pipeline changes: `python -m unittest discover -s tests -v`, `python -m src.review`, and `python -c "import src.main"`. Run the skill validator when changing this skill.

Deliver the MP4, contact sheet and a concise account of actual checks and remaining issues. Keep publication separate from previews; publish only when the user requests it. Avoid changing unrelated schedules, tokens, account settings or old renders.
