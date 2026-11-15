"""Prompt formulas that keep every shot on-model. One place, so tests and docs match the code."""

CAMERA_PHRASE = {
    "static": "locked-off camera, only the character moves",
    "pan_left": "smooth slow camera pan to the left",
    "pan_right": "smooth slow camera pan to the right",
    "truck_in": "camera trucks forward toward the subject",
    "truck_out": "camera trucks backward away from the subject",
    "push_in": "slow push-in on the face",
    "pull_out": "slow pull-out revealing the scene",
    "whip_zoom": "fast whip zoom with motion-blur streaks, then settles",
    "dutch_tilt": "camera tilted in a dutch angle, slight roll",
    "crane_up": "camera cranes upward",
    "orbit": "camera orbits a quarter turn around the subject",
}

# 12 principles, applied by beat. Appended to the motion prompt so Kling/Runway exaggerate the right thing.
BEAT_DYNAMICS = {
    "hook": "strong staging, snappy exaggerated pose, instant eye contact",
    "setup": "clear staging, gentle follow-through on cloth and hair",
    "escalation": "anticipation crouch before the move, squash and stretch on impact",
    "twist": "sudden hold then overshoot, exaggerated take, smear frame on the fastest motion",
    "payoff": "big squash and stretch, settle with slow-in slow-out, readable final pose",
    "loop": "ends on the opening pose so the first frame repeats",
}


def character_lock(cast, ids):
    by = {c["id"]: c for c in cast}
    return "; ".join(f"{by[i]['name']}: {by[i]['look']}" for i in ids if i in by)


def keyframe_prompt(bible, cast, shot):
    """Formula: prefix, LoRA trigger, locked looks, expression, action, shot size, setting, suffix."""
    parts = [bible["style_prefix"], bible.get("lora", {}).get("trigger", ""),
             character_lock(cast, shot.get("characters", [])),
             f"{shot['expression_state']} expression", shot["character_action"],
             shot["shot_size"].replace("_", " ") + " shot", shot["setting"], bible["style_suffix"]]
    return ", ".join(p for p in parts if p)


def motion_prompt(shot):
    return (f"{shot['visual_prompt_i2v']}. {CAMERA_PHRASE.get(shot['camera_motion'], '')}. "
            f"{BEAT_DYNAMICS.get(shot['beat'], '')}. Keep the character's face, outfit and "
            f"line style identical to the first frame; flat cel shading stays flat.")


def turnaround_prompts(bible, char):
    return {v: f"{bible['style_prefix']}, {bible.get('lora', {}).get('trigger', '')}, character model sheet, "
               f"{char['name']}: {char['look']}, {v}, neutral expression, full body, plain light-grey background, "
               f"{bible['style_suffix']}" for v in bible["turnaround_views"]}


def expression_prompts(bible, char):
    return {e: f"{bible['style_prefix']}, {bible.get('lora', {}).get('trigger', '')}, {char['name']}: {char['look']}, "
               f"head and shoulders, {e} expression, front view, plain light-grey background, {bible['style_suffix']}"
            for e in bible["expression_matrix"]}
