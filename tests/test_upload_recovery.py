import copy
import tempfile
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from src import media_library, render, sync_state, visual_beats, visuals
from src.common import load_config
from src.run_summary import summarize


class UploadRecoveryTests(unittest.TestCase):
    def test_visual_cuts_preserve_voice_words_sources_and_complete_narration(self):
        script = {"sentences": [{"text": "Your PC hides a secret"},
                                 {"text": "one two three four five six seven eight nine ten eleven twelve",
                                  "source_quote": "Evidence", "visual": "PC board"}]}
        words = [{"text": w, "start": 2 + i * .6, "end": 2.5 + i * .6}
                 for i, w in enumerate(script["sentences"][1]["text"].split())]
        voice = {"wav": "original.wav", "words": words, "duration": 9.2,
                 "sentences": [{"start": .12, "end": 1.8}, {"start": 2, "end": 9.2}]}
        before = copy.deepcopy((script, voice))
        edited, timed = visual_beats.prepare(script, voice, 9.65)
        self.assertEqual((script, voice), before)
        self.assertEqual(timed["wav"], voice["wav"])
        self.assertIs(timed["words"], voice["words"])
        self.assertEqual(" ".join(s["text"] for s in edited["sentences"]),
                         " ".join(s["text"] for s in script["sentences"]))
        self.assertTrue(all(s["source_quote"] == "Evidence" for s in edited["sentences"][1:]))
        durs = render.scene_durations(timed, 9.65)
        self.assertLessEqual(max(durs), 5)
        self.assertAlmostEqual(sum(durs), 290 / 30)

    def test_recent_archive_assets_can_fill_distinct_scenes(self):
        records = [{"kind": "video", "path": Path(f"{i}.mp4"), "id": str(i),
                    "source_url": f"https://example.com/{i}", "license": "Public domain", "credit": "Archive"}
                   for i in range(3)]
        def find(queries, excluded, **kwargs):
            return next((dict(r) for r in records if r["id"] not in excluded), None)
        with tempfile.TemporaryDirectory() as folder, patch.object(media_library, "find", side_effect=find):
            scenes = visuals.plan_visuals({"topic": "PC", "sentences": [{"visual": "PC"}] * 3},
                                         [2] * 3, load_config(), {"recent_clip_ids": ["0", "1", "2"]},
                                         Path(folder), offline=True)
        self.assertEqual(visuals.assess_visuals(scenes, load_config())["status"], "PASS")

    def test_concurrent_receipts_and_independent_updates_are_preserved(self):
        base = {"videos": [{"file": "a.mp4", "video_id": None}], "recent_clip_ids": ["a"]}
        remote = {"videos": [{"file": "a.mp4", "video_id": "yt"}, {"file": "b.mp4", "video_id": "b"}],
                  "recent_clip_ids": ["a", "b"]}
        local = {"videos": [{"file": "a.mp4", "video_id": None, "ig_id": "ig"}], "recent_clip_ids": ["a", "c"]}
        merged = sync_state.merge(base, remote, local)
        self.assertEqual(merged["videos"][0], {"file": "a.mp4", "video_id": "yt", "ig_id": "ig"})
        self.assertEqual(merged["videos"][1]["video_id"], "b")
        self.assertEqual(merged["recent_clip_ids"], ["a", "b", "c"])
        with self.assertRaises(ValueError):
            sync_state.merge({"video_id": None}, {"video_id": "one"}, {"video_id": "two"})

    def test_summary_reports_actual_quality_reason_when_visual_check_passed(self):
        text = summarize({"videos": [{"file": "a.mp4", "upload_blocked": True, "visual_check": "PASS",
                                     "block_reasons": ["scene too long", "scene too long"]}]}, ["a.mp4"])
        self.assertIn("scene too long", text)
        self.assertNotIn("(PASS)", text)
        self.assertEqual(text.count("scene too long"), 1)

    def test_real_git_conflict_preserves_both_upload_receipts(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            def command(cwd, *args):
                return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                                      text=True, encoding="utf-8")
            remote, first, second = [root / n for n in ("remote.git", "first", "second")]
            command(root, "init", "--bare", str(remote))
            command(root, "clone", str(remote), str(first))
            command(first, "checkout", "-b", "main")
            command(first, "config", "user.name", "Test")
            command(first, "config", "user.email", "test@example.com")
            (first / "data").mkdir()
            state = first / "data/history.json"
            state.write_text('{"videos": []}', encoding="utf-8")
            command(first, "add", ".")
            command(first, "commit", "-m", "Base")
            command(first, "push", "origin", "main")
            command(root, "clone", "--branch", "main", str(remote), str(second))
            command(second, "config", "user.name", "Test")
            command(second, "config", "user.email", "test@example.com")
            for repo, name in ((first, "one"), (second, "two")):
                (repo / "data/history.json").write_text(
                    '{"videos": [{"file": "' + name + '.mp4", "video_id": "' + name + '"}]}', encoding="utf-8")
                command(repo, "add", ".")
                command(repo, "commit", "-m", name)
            command(first, "push", "origin", "main")
            def isolated_git(*args, **kwargs):
                import os
                return subprocess.run(["git", *args], cwd=second, capture_output=True,
                                      text=True, encoding="utf-8", env=dict(os.environ, GIT_EDITOR="true"), **kwargs)
            with patch.object(sync_state, "git", side_effect=isolated_git), \
                    patch.object(sync_state, "resolve_json_conflicts", wraps=sync_state.resolve_json_conflicts):
                # The resolver reads worktree paths relative to its working directory.
                import os
                previous = Path.cwd()
                try:
                    os.chdir(second)
                    sync_state.sync()
                finally:
                    os.chdir(previous)
            import json
            data = json.loads(command(second, "show", "origin/main:data/history.json").stdout)
            self.assertEqual({v["video_id"] for v in data["videos"]}, {"one", "two"})
