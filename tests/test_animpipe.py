import copy
import json
import tempfile
import unittest
from pathlib import Path

from src.animpipe import assemble, pipeline, prompts, storyboard
from src.animpipe.schema import validate

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "assets" / "anim" / "example_storyboard.json"


def example():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


class SchemaTests(unittest.TestCase):
    def test_example_is_valid_and_timestamped(self):
        sb = example()
        self.assertEqual(validate(sb), [])
        self.assertEqual(sb["shots"][0]["timestamp_start"], 0)
        self.assertAlmostEqual(sb["shots"][1]["timestamp_start"], 2.4)

    def test_catches_problems(self):
        sb = example()
        sb["shots"][0]["duration_seconds"] = 9
        sb["shots"][1]["speaker"] = "ghost"
        sb["shots"][-1]["beat"] = "setup"
        text = "\n".join(validate(sb))
        self.assertIn("duration_seconds", text)
        self.assertIn("ghost", text)
        self.assertIn("payoff or loop", text)

    def test_generate_retries_with_errors(self):
        bad, good, seen = example(), example(), []
        bad["shots"][2]["transition"] = "spin"

        def ask(prompt):
            seen.append(prompt)
            return copy.deepcopy(bad if len(seen) == 1 else good)

        self.assertEqual(validate(storyboard.generate("x", {}, ask=ask)), [])
        self.assertIn("transition must be one of", seen[1])


class PromptTests(unittest.TestCase):
    def test_keyframe_prompt_locks_look_and_style(self):
        sb, bible = example(), pipeline.load_bible()
        p = prompts.keyframe_prompt(bible, sb["cast"], sb["shots"][0])
        self.assertIn(sb["cast"][0]["look"], p)
        self.assertIn(bible["style_prefix"], p)
        self.assertEqual(len(prompts.turnaround_prompts(bible, sb["cast"][0])), 4)

    def test_transitions_keep_timeline_length(self):
        shots = example()["shots"]
        ov = assemble.overlaps(shots)
        self.assertEqual(ov[-1], 0)
        self.assertEqual(ov[0], 0.4)


class DryRunTests(unittest.TestCase):
    def test_end_to_end_dry_run(self):
        with tempfile.TemporaryDirectory() as d:
            final = pipeline.run(storyboard_path=EXAMPLE, work=Path(d), dry_run=True)
            self.assertGreater(final.stat().st_size, 10_000)
            # second run reuses every cached asset
            mtime = (Path(d) / "key_s01.png").stat().st_mtime
            pipeline.run(storyboard_path=EXAMPLE, work=Path(d), dry_run=True)
            self.assertEqual(mtime, (Path(d) / "key_s01.png").stat().st_mtime)


if __name__ == "__main__":
    unittest.main()
