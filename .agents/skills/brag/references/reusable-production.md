# Shared production system

## Defaults and precedence

`config.yaml` enables full-screen visuals, animation/effects, cartoon and the review gate.
`assets/creative_presets.json` supplies three reusable palette/motion presets:
`kinetic-tech`, `cinematic-tech`, `playful-tech`. A preset supplies defaults;
project cartoon settings override them. A storyboard's explicitly chosen preset
supplies that film's palette, then its individual overrides win.

Both `src.main` and `src.storyboard` use `src.creative.configure` and record the
resolved production settings in the artifact. Do not maintain a separate one-off
renderer or hardcode an Apollo topic into the shared character animation.

```json
{
  "creative": {
    "preset": "playful-tech",
    "cartoon": {
      "prop": "mouse",
      "seed": 19,
      "energy": 1.1,
      "accent": "#FFE66D",
      "secondary": "#68F2C4",
      "tunic": "#9874E7",
      "poses": ["up", "point", "thumb"],
      "expressions": ["shock", "neutral", "smile", "grin"]
    }
  }
}
```

`prop: auto` selects a mouse for mouse topics, a network for internet/network
topics, a screen for display/software topics, and a chip otherwise. These are
schematic illustrations, not historical reconstructions. Explicit props are
`chip`, `mouse`, `network`, `screen`. Animation cache identity includes the resolved
settings and all relevant engine sources; changing a palette/prop invalidates it.

Per sentence, reuse `motion` (`push`, `pull`, `hold`), `transition` (`cut`, `fade-in`,
`dip`), `effect` (`none`, `focus`, `impact`) and `crop_position` (`[x,y]`, 0–1).
The crop position chooses the available left/top, center or right/bottom crop;
it does not stretch the image or recover detail outside the source.

## Commands

```bash
python -m src.creative presets
python -m src.creative init assets/new-short.json --topic "Computer mouse" --preset playful-tech
python -m src.media_library fetch "Computer mouse" --photos 3 --videos 1
python -m src.storyboard assets/new-short.json
python -m src.production_review out/new-short.json
```

Fill the draft with researched source records, licensed assets and narration
before the storyboard command. A fresh narration needs a fresh storyboard name.
`--render-only` reuses an existing work directory's sources and matching voice.
For existing timed audio, preview props with:

```bash
python -m src.cartoon out/work_my-short --stills --prop mouse --preset playful-tech
```

## Automatic review

Every completed render calls `production_review.build_review`. Its technical
review decodes the entire export, checks dimensions/fps/duration, detects frozen
spans/black gaps, and measures exported audio LUFS/true peak.

Its production review also checks full-screen source plans, motion/transition/
effect settings, actual ASS caption events, rendered cartoon duration and the
mixer's SFX/voice-preservation measurements. Saved evidence remains usable after
temporary work files are cleaned up. Source coverage/repetition and script checks
feed the same report. Missing or failed checks block direct/queued publishing.
Older queue entries without evidence need re-rendering under the current package.
The review also fingerprints the MP4. Direct artifact publishing and queue posting
reject a file replaced after review. The review command updates the artifact's
saved master status and fingerprint without uploading or changing posting history.

Contact sheets and beat sheets are review aids. The automatic system does not
certify historical truth, tasteful cropping, lip sync or readability in every
frame. Inspect the sample sheet and complete master for those decisions.
