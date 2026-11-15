import copy
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import film


def story():
    return film.load_story(film.STORIES / "clocktower-bo.json")


def voices(s):
    d = {"title": 1.5, "moral": 4.0}
    for i, sc in enumerate(s["scenes"]):
        for j, _ in enumerate(sc["beats"]):
            d[f"s{i}b{j}"] = 3.0
    return {"durations": d, "files": {}}


class FilmStoryTests(unittest.TestCase):
    def test_bundled_stories_are_valid_and_have_a_moral(self):
        paths = sorted(film.STORIES.glob("*.json"))
        self.assertGreaterEqual(len(paths), 3)
        for p in paths:
            s = film.load_story(p)
            self.assertTrue(s["moral"])
            self.assertGreaterEqual(len(s["scenes"]), 4)

    def test_validation_reports_every_problem(self):
        s = copy.deepcopy(story())
        s["scenes"][0]["beats"][0]["emotion"] = "dancing"
        s["scenes"][1]["beats"][0]["who"] = "ghost"
        s["scenes"][2]["stage"][1]["slot"] = s["scenes"][2]["stage"][0]["slot"]
        s["moral"] = ""
        with self.assertRaises(ValueError) as ctx:
            film.validate(s)
        message = str(ctx.exception)
        for fragment in ("emotion must be", "speaker must be", "slots must be unique", "missing moral"):
            self.assertIn(fragment, message)

    def test_speaker_must_be_on_stage(self):
        s = copy.deepcopy(story())
        s["scenes"][1]["beats"][1]["who"] = "mira"  # scene 2 stages only Bo
        with self.assertRaises(ValueError):
            film.validate(s)


class FilmTimelineTests(unittest.TestCase):
    def test_lines_never_overlap_and_scenes_tile_the_film(self):
        s = story()
        spec, clips, total = film.build_timeline(s, voices(s))
        starts = [c["start"] for c in clips]
        self.assertEqual(starts, sorted(starts))
        self.assertEqual(spec["scenes"][0]["a"], spec["title"]["b"])
        for a, b in zip(spec["scenes"], spec["scenes"][1:]):
            self.assertEqual(a["b"], b["a"])
            self.assertEqual(a["beats"][0]["a"], a["a"])
            self.assertEqual(a["beats"][-1]["b"], a["b"])
        self.assertLess(spec["scenes"][-1]["b"], spec["moral"]["a"] + 5)
        self.assertEqual(spec["frames"], round(total * film.FPS))

    def test_each_voice_clip_fits_inside_its_own_beat(self):
        s = story()
        voice = voices(s)
        spec, clips, _ = film.build_timeline(s, voice)
        starts = {c["key"]: c["start"] for c in clips}
        for i, sc in enumerate(spec["scenes"]):
            for j, beat in enumerate(sc["beats"]):
                a = starts[f"s{i}b{j}"] * film.FPS
                end = a + voice["durations"][f"s{i}b{j}"] * film.FPS
                self.assertGreaterEqual(a, beat["a"] - 1)
                self.assertLessEqual(end, beat["b"] + 1)
                self.assertEqual(len(beat["words"]), len(beat["text"].split()))
                self.assertTrue(all(w["a"] < w["b"] for w in beat["words"]))

    def test_characters_walk_in_only_when_new_to_the_stage(self):
        s = story()
        spec, _, _ = film.build_timeline(s, voices(s))
        first = spec["scenes"][0]["beats"][0]
        self.assertEqual(first["at"], first["to"])  # the opening poster already shows the cast
        third = spec["scenes"][2]["beats"]
        self.assertEqual(third[0]["at"]["mira"], "off")  # Mira was not in scene 2, so she walks on
        self.assertEqual(third[0]["to"]["mira"], "center")
        self.assertEqual(third[0]["at"]["bo"], "left")  # Bo was already on stage
        self.assertEqual(third[0]["to"]["tinker"], "off")  # "enter": "later" waits for his move
        self.assertEqual((third[3]["at"]["tinker"], third[3]["to"]["tinker"]), ("off", "right"))

    def test_moves_carry_into_later_beats(self):
        s = story()
        rows = film.blocking(s)[1]
        self.assertEqual([to["bo"] for _, to in rows], ["center", "right", "right", "center"])

    def test_two_characters_cannot_share_a_slot_after_a_move(self):
        s = copy.deepcopy(story())
        s["scenes"][0]["beats"][2]["move"] = {"mira": "left"}
        with self.assertRaisesRegex(ValueError, "share a slot"):
            film.validate(s)

    def test_a_character_cannot_speak_off_stage(self):
        s = copy.deepcopy(story())
        s["scenes"][0]["beats"][2]["move"] = {"mira": "off"}
        with self.assertRaisesRegex(ValueError, "off stage"):
            film.validate(s)

    def test_animal_and_robot_cast_need_no_human_outfit(self):
        s = film.load_story(film.STORIES / "fox-password.json")
        self.assertEqual({c["species"] for c in s["cast"].values()}, {"fox", "bear", "robot"})
        spec, _, _ = film.build_timeline(s, voices(s))
        self.assertEqual(spec["cast"]["bolt"]["species"], "robot")
        self.assertTrue(all(p["kind"] in film.PROPS for sc in spec["scenes"] for p in sc["props"]))

    def test_transitions_rotate_unless_a_scene_names_one(self):
        s = story()
        spec, _, _ = film.build_timeline(s, voices(s))
        kinds = [sc["transition"] for sc in spec["scenes"]]
        self.assertEqual(kinds[2], "iris")
        self.assertTrue(set(kinds) <= set(film.TRANSITIONS))

    def test_overlong_film_is_rejected(self):
        s = story()
        spec, _, total = film.build_timeline(s, {"durations": {k: 30.0 for k in voices(s)["durations"]}, "files": {}})
        self.assertGreater(total, film.MAX_SECONDS)

    def test_signature_changes_when_a_line_or_voice_changes(self):
        s = story()
        base = film._signature(s)
        t = copy.deepcopy(s)
        t["scenes"][0]["beats"][0]["text"] += " Again."
        self.assertNotEqual(base, film._signature(t))
        u = copy.deepcopy(s)
        u["cast"]["bo"]["voice"] = "am_adam"
        self.assertNotEqual(base, film._signature(u))

    def test_metadata_discloses_ai_and_states_the_moral(self):
        s = story()
        spec, _, total = film.build_timeline(s, voices(s))
        meta = film.metadata(s, spec, total)
        self.assertIn("AI-generated", meta["description"])
        self.assertIn(s["moral"], meta["description"])
        self.assertIn("0:00 Intro", meta["description"])
        json.dumps(meta)


class FilmRenderPlanTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node is required for browser timeline logic")
    def test_resolution_pause_keeps_last_scene_and_camera(self):
        s = story()
        spec, _, _ = film.build_timeline(s, voices(s))
        source = (film.KIT / "film/main.js").read_text(encoding="utf-8")
        shared = (film.KIT / "film/stage.js").read_text(encoding="utf-8")
        # Execute the renderer's actual frame-selection and camera functions,
        # without requiring a browser for this timeline regression.
        selection = shared[shared.index("function segmentAt("):shared.index("// Where a character stands")]
        camera = (shared[shared.index("function speakerX("):shared.index("// ───────────── acting")]
                  + source[source.index("function camera("):source.index("function propsLayer(")])
        script = """
const assert = require('node:assert/strict');
const spec = SPEC;
const SLOT = {farleft:150, left:275, center:540, right:805, farright:930};
const clamp = x => Math.max(0, Math.min(1, x));
const lerp = (a,b,t) => a+(b-a)*t;
const M = {smooth: x => x*x*(3-2*x)};
SELECTION
CAMERA
const sc = spec.scenes.at(-1);
for (let f = sc.b; f < spec.moral.a; f++) {
  const seg = segmentAt(f);
  assert.equal(seg.sc, sc, 'resolution pause returned to the opening scene');
  const before = camera(segmentAt(sc.b-1), sc.b-1);
  const after = camera(seg, f);
  assert.equal(after.x, before.x, 'camera returned to the first speaker');
  assert.ok(Math.abs(after.z-before.z) < .01, 'camera zoom jumped in the pause');
}
""".replace("SPEC", json.dumps(spec)).replace("SELECTION", selection).replace("CAMERA", camera).replace("export function", "function")
        subprocess.run([shutil.which("node"), "-e", script], check=True, capture_output=True, text=True)

    def test_world_look_is_default_and_ships_the_3d_engine(self):
        self.assertEqual(film.DEFAULT_LOOK, "world")
        world = {name: src for src, name in film.engine_sources("world")}
        flat = {name: src for src, name in film.engine_sources("flat")}
        self.assertEqual(world["main.js"], film.KIT / "film3d/main.js")
        self.assertEqual(flat["main.js"], film.KIT / "film/main.js")
        for name in ("lib/three.module.js", "paint.js", "stage.js", "critters.js", "props.js", "motion.js"):
            self.assertTrue(world[name].exists(), name)
        self.assertNotIn("lib/three.module.js", flat)
        self.assertEqual(world["stage.js"], flat["stage.js"])  # one source of staging, captions and cards
        with self.assertRaises(ValueError):
            film.engine_sources("watercolor")

    def test_frame_cache_is_keyed_by_look(self):
        spec, _, _ = film.build_timeline(story(), voices(story()))
        self.assertNotEqual(film.engine_hash(spec, "world"), film.engine_hash(spec, "flat"))

    def test_prepared_world_folder_holds_every_module_the_engine_imports(self):
        if not shutil.which("node"):
            self.skipTest("Node is required to build toon.js")
        spec, _, _ = film.build_timeline(story(), voices(story()))
        with tempfile.TemporaryDirectory() as tmp:
            web = film.prepare_web(spec, Path(tmp), "world")
            for js in web.glob("*.js"):
                for dep in re.findall(r"from '\./([^']+)'", js.read_text(encoding="utf-8")):
                    self.assertTrue((web / dep).exists(), f"{js.name} imports missing {dep}")

    def test_frames_split_into_contiguous_worker_runs_covering_everything(self):
        parts = film.chunks(list(range(100)), 4)
        self.assertEqual(parts, ["0-24", "25-49", "50-74", "75-99"])
        self.assertEqual(film.chunks([3, 4, 9], 1), ["3-4,9"])
        self.assertEqual(len(film.chunks([1, 2], 8)), 2)


class FilmGenerateTests(unittest.TestCase):
    def model_draft(self):
        s = copy.deepcopy(story())
        cast = [dict(c, id=k) for k, c in s["cast"].items()]
        s["cast"] = cast
        return s

    def test_repair_fixes_model_slips_without_losing_the_story(self):
        draft = film._from_model(self.model_draft())
        draft["scenes"][0]["bg"] = "space station"
        draft["scenes"][0]["beats"][0]["emotion"] = "melancholy"
        draft["scenes"][0]["beats"][1]["emote"] = "none"
        draft["cast"]["mira"]["voice"] = draft["cast"]["bo"]["voice"]
        fixed = film.repair(draft)
        film.validate(fixed)
        self.assertEqual(fixed["scenes"][0]["bg"], "meadow")
        self.assertNotEqual(fixed["cast"]["mira"]["voice"], fixed["cast"]["bo"]["voice"])

    def test_generate_feeds_errors_back_until_the_story_is_valid(self):
        bad = self.model_draft()
        bad["moral"] = ""
        good = self.model_draft()
        prompts, replies = [], [bad, good]

        def ask(prompt):
            prompts.append(prompt)
            return copy.deepcopy(replies.pop(0))
        with patch.object(film, "GENERATED", Path(tempfile.mkdtemp())):
            path = film.generate_story("asking for help", {}, ask=ask)
            self.assertTrue(path.exists())
        self.assertEqual(len(prompts), 2)
        self.assertIn("missing moral", prompts[1])

    def test_generate_gives_up_after_the_attempt_limit(self):
        bad = self.model_draft()
        bad["moral"] = ""
        with patch.object(film, "GENERATED", Path(tempfile.mkdtemp())):
            with self.assertRaises(ValueError):
                film.generate_story("x", {}, attempts=2, ask=lambda p: copy.deepcopy(bad))


if __name__ == "__main__":
    unittest.main()
