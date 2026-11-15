"""Concept -> validated storyboard via an LLM, with the validation errors fed back (like src/film.py)."""
import json

from ..common import log
from .schema import (STORYBOARD_SCHEMA, validate, MIN_DUR, MAX_DUR, HOOK_MAX)

BRIEF = f"""You are an animation director writing a vertical 2D cartoon short (about 30-45 seconds).
Return a shot-by-shot storyboard as JSON.
- 14 to 22 shots. Each shot lasts {MIN_DUR}-{MAX_DUR} seconds; aim for a new beat every 1.5-3 seconds.
- Shot 1 is the hook (beat "hook", {HOOK_MAX}s or less): a surprising image or question, no setup.
- Beat order: hook, setup, escalation, twist, payoff. The last shot is "payoff" or "loop" and echoes shot 1.
- narration_chunk is spoken in that shot, 4-12 words, simple words. Use one speaker per shot (a cast id or "narrator").
- Cast: 1-3 characters. `look` is a fixed one-sentence design (hair, outfit, colours, one prop) reused unchanged in every shot.
- visual_prompt_i2v: describe MOTION only (what moves, how, with anticipation and exaggeration), not the character design.
- Vary shot_size and camera_motion; no two neighbouring shots with the same camera move.
- continues_previous is true only when the shot is the same continuous action as the one before.
- sound_fx_cues: 0-2 per shot, at_seconds inside the shot, prompt is a short foley description.
- voice_emotion_tags: 1-2 lowercase words such as excited, whispers, laughs.
- Original fiction or well-known facts only. Nothing frightening beyond mild peril."""


def generate(concept, cfg, attempts=3, ask=None):
    if ask is None:
        from ..script_gen import gemini_json

        def ask(prompt):
            return gemini_json(prompt, STORYBOARD_SCHEMA, cfg, temperature=0.9)
    prompt = f"{BRIEF}\n\nConcept: {concept}"
    errs = []
    for n in range(1, attempts + 1):
        sb = ask(prompt)
        errs = validate(sb)
        if not errs:
            return sb
        log(f"Storyboard draft {n} has {len(errs)} problems; asking again")
        prompt = (f"{BRIEF}\n\nConcept: {concept}\n\nYour previous draft had these problems:\n- "
                  + "\n- ".join(errs[:25]) + f"\n\nPrevious draft:\n{json.dumps(sb)[:14000]}\n\nReturn the corrected full storyboard.")
    raise ValueError("storyboard still invalid:\n" + "\n".join(errs[:25]))
