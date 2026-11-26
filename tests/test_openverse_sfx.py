"""Openverse visuals provider and the real-SFX library, without network."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import soundfile as sf

from src import cartoon_audio, openverse, sfx_library, visuals


def _item(**kw):
    base = {"id": "abc-123", "title": "Floppy disk on a desk", "url": "https://example.org/f.jpg",
            "foreign_landing_url": "https://example.org/page", "creator": "Jo", "source": "flickr",
            "license": "by", "license_version": "2.0", "width": 1600, "height": 1200, "mature": False,
            "tags": [{"name": "floppy"}, {"name": "disk"}]}
    base.update(kw)
    return base


class OpenverseLicenceTest(unittest.TestCase):
    def test_names(self):
        self.assertEqual(openverse.license_name(_item()), "CC BY 2.0")
        self.assertEqual(openverse.license_name(_item(license="cc0", license_version="1.0")), "CC0 1.0")

    def test_reusable_excludes_nc_nd_and_mature(self):
        self.assertTrue(openverse.reusable(_item()))
        for code in ("by-nc", "by-nd", "by-nc-sa", "nc-sampling+"):
            self.assertFalse(openverse.reusable(_item(license=code)), code)
        self.assertFalse(openverse.reusable(_item(mature=True)))
        self.assertFalse(openverse.reusable(_item(), public_domain_only=True))
        self.assertTrue(openverse.reusable(_item(license="pdm"), public_domain_only=True))

    def test_credit_names_creator_source_licence_and_page(self):
        c = openverse.credit(_item())
        for part in ("Jo", "Flickr", "CC BY 2.0", "https://example.org/page"):
            self.assertIn(part, c)


class OpenversePhotoTest(unittest.TestCase):
    def _run(self, results):
        cfg = {"channel": {}, "visuals": {}}
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(openverse, "search", return_value=results), \
                mock.patch.object(visuals, "_save_photo", return_value=None), \
                mock.patch.object(visuals, "compose_still", side_effect=lambda src, dst, style: dst):
            return visuals.openverse_photo(["floppy disk"], cfg, Path(tmp), 0, set(), -2)

    def test_matching_photo_is_credited(self):
        m = self._run([_item()])
        self.assertEqual(m["provider"], "openverse")
        self.assertEqual(m["license"], "CC BY 2.0")
        self.assertEqual(m["source_url"], "https://example.org/page")
        self.assertTrue(m["credit"])

    def test_tags_alone_do_not_match(self):
        self.assertIsNone(self._run([_item(title="Box with cover")]))

    def test_nc_small_and_logo_rejected(self):
        self.assertIsNone(self._run([_item(license="by-nc"), _item(id="2", width=400),
                                     _item(id="3", title="Floppy disk logo")]))


class SfxLibraryTest(unittest.TestCase):
    def test_pick_empty_and_filled(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(sfx_library, "SFX_DIR", Path(tmp)):
            sfx_library._cache.clear()
            self.assertIsNone(sfx_library.pick("whoosh"))
            self.assertIsNone(cartoon_audio._real_cue(1, False, None))
            folder = Path(tmp) / "openverse" / "whoosh"
            folder.mkdir(parents=True)
            sf.write(folder / "w.flac", np.sin(np.linspace(0, 200, 24000)).astype(np.float32) * .5, 24000)
            (Path(tmp) / "openverse" / "catalog.json").write_text(json.dumps([
                {"file": "whoosh/w.flac", "type": "whoosh", "hit": 0, "hits_in_source": 1, "id": "x",
                 "source": "t", "license": "CC0 1.0"}]), encoding="utf-8")
            clip = sfx_library.pick("whoosh", 5, max_s=.5)
            self.assertEqual(len(clip), 24000)  # resampled to 48 kHz, cut to 0.5 s
            cue = cartoon_audio._real_cue(1, True, "flash")
            self.assertAlmostEqual(float(np.abs(cue).max()), .45, places=2)
            sfx_library._cache.clear()


if __name__ == "__main__":
    unittest.main()
