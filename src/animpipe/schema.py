"""AI Director storyboard schema and validation (no third-party schema lib)."""
import json

CAMERA = ["static", "pan_left", "pan_right", "truck_in", "truck_out", "push_in", "pull_out",
          "whip_zoom", "dutch_tilt", "crane_up", "orbit"]
SHOT_SIZE = ["extreme_wide", "wide", "medium", "close_up", "extreme_close_up", "over_shoulder"]
BEAT = ["hook", "setup", "escalation", "twist", "payoff", "loop"]
TRANSITION = ["cut", "dissolve", "whip"]
EXPRESSION = ["neutral", "happy", "excited", "surprised", "scared", "sad", "angry", "smug", "confused", "determined"]

MIN_DUR, MAX_DUR = 1.5, 4.0     # hard limits: beat every 1.5-3 s, up to 4 s for a payoff
HOOK_MAX = 3.0


def _s(**kw):
    return {"type": "STRING", **kw}


def _enum(values):
    return {"type": "STRING", "enum": values}


# Gemini-compatible (OpenAPI subset) response schema. `timestamp_start` is computed, not asked for.
STORYBOARD_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "title": _s(), "logline": _s(), "ambient_bed": _s(),
        "cast": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "id": _s(), "name": _s(), "look": _s(), "voice_hint": _s()},
            "required": ["id", "name", "look", "voice_hint"]}},
        "shots": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "shot_id": _s(),
            "duration_seconds": {"type": "NUMBER"},
            "beat": _enum(BEAT),
            "narration_chunk": _s(),
            "speaker": _s(),
            "voice_emotion_tags": {"type": "ARRAY", "items": _s()},
            "camera_motion": _enum(CAMERA),
            "shot_size": _enum(SHOT_SIZE),
            "characters": {"type": "ARRAY", "items": _s()},
            "setting": _s(),
            "character_action": _s(),
            "expression_state": _enum(EXPRESSION),
            "visual_prompt_i2v": _s(),
            "sound_fx_cues": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
                "cue": _s(), "at_seconds": {"type": "NUMBER"}, "prompt": _s()},
                "required": ["cue", "at_seconds", "prompt"]}},
            "transition": _enum(TRANSITION),
            "continues_previous": {"type": "BOOLEAN"}},
            "required": ["shot_id", "duration_seconds", "beat", "narration_chunk", "speaker",
                         "camera_motion", "shot_size", "characters", "setting", "character_action",
                         "expression_state", "visual_prompt_i2v", "transition", "continues_previous"]}},
    },
    "required": ["title", "logline", "cast", "shots"],
}


def validate(sb: dict) -> list:
    """Return a list of problems. Empty list = valid. Also fills `timestamp_start`."""
    errs = []
    cast = {c.get("id") for c in sb.get("cast", [])}
    if not cast:
        errs.append("cast is empty")
    shots = sb.get("shots") or []
    if len(shots) < 3:
        errs.append("need at least 3 shots")
    seen, t = set(), 0.0
    for i, s in enumerate(shots):
        sid = s.get("shot_id", f"#{i}")
        if sid in seen:
            errs.append(f"{sid}: duplicate shot_id")
        seen.add(sid)
        d = s.get("duration_seconds")
        if not isinstance(d, (int, float)) or not MIN_DUR <= d <= MAX_DUR:
            errs.append(f"{sid}: duration_seconds must be {MIN_DUR}-{MAX_DUR}")
            d = 2.0
        for key, allowed in (("camera_motion", CAMERA), ("shot_size", SHOT_SIZE), ("beat", BEAT),
                             ("transition", TRANSITION), ("expression_state", EXPRESSION)):
            if s.get(key) not in allowed:
                errs.append(f"{sid}: {key} must be one of {allowed}")
        if s.get("speaker") not in cast | {"narrator"}:
            errs.append(f"{sid}: speaker '{s.get('speaker')}' not in cast")
        for c in s.get("characters", []):
            if c not in cast:
                errs.append(f"{sid}: character '{c}' not in cast")
        for k in ("narration_chunk", "visual_prompt_i2v", "character_action", "setting"):
            if not str(s.get(k, "")).strip():
                errs.append(f"{sid}: {k} is empty")
        for fx in s.get("sound_fx_cues", []) or []:
            if not 0 <= fx.get("at_seconds", -1) <= d:
                errs.append(f"{sid}: sound cue '{fx.get('cue')}' outside the shot")
        if i == 0 and (s.get("beat") != "hook" or d > HOOK_MAX):
            errs.append(f"{sid}: first shot must be a hook of {HOOK_MAX}s or less")
        if i == 0 and s.get("continues_previous"):
            errs.append(f"{sid}: first shot cannot continue a previous shot")
        s["timestamp_start"] = round(t, 3)
        t += d
    if shots and shots[-1].get("beat") not in ("payoff", "loop"):
        errs.append("last shot must be a payoff or loop")
    return errs


def write_schema_file(path):
    path.write_text(json.dumps(STORYBOARD_SCHEMA, indent=2), encoding="utf-8")
