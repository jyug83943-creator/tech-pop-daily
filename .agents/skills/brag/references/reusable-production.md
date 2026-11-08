# Shared production system

## Defaults and precedence

The three presets now define different art directions, not just palettes:

- `kinetic-tech`: bold editorial; a brief filled headline, centred uppercase
  captions, presenter staging and directional cuts/reveals.
- `cinematic-tech`: museum documentary; a minimal unboxed title, left-aligned
  natural-case captions, a smaller host and a quiet stage without orbit particles.
- `playful-tech`: comic explainer; an underlined opening title, two-word caption
  beats, larger character/prop staging and shaped reveals.

All keep the source full-screen. Headlines clear after 2.2–2.8 seconds; the small
series badge and channel handle provide continuity. Cartoon props carry a short
`ILLUSTRATION` label rather than a long implementation footer. The art direction
selects a coherent transition family, and per-reel mixing varies its order,
font, palette, entrance, pattern and voice. Each next automatic reel chooses a
different preset from the previous one.

Caption controls include `layout: center|left`, `casing: upper|natural`,
`headline_style: filled|minimal|underline`, and `headline_seconds: 1–4.5`.
`cartoon.stage_layout` accepts `presenter`, `gallery`, or `comic`. Caption width
reserves the right edge in both layouts. Check actual crops and text at phone
size; these local coordinates are not a platform-wide safe-zone guarantee.

`config.yaml` enables full-screen visuals, animation/effects, cartoon and the review gate.
`assets/creative_presets.json` supplies three reusable palette/motion presets:
`kinetic-tech`, `cinematic-tech`, `playful-tech`. A preset supplies defaults;
project settings override them. A storyboard's explicitly chosen preset
supplies that film's palette, then its individual overrides win.

Presets now carry camera, transition and caption recipes as well as host styling.
`kinetic-tech` uses a 4% push/pull and three-word caption
groups; `cinematic-tech` uses a 2.5% camera move and a
restrained caption style; `playful-tech` uses 5.5% movement and two-word groups.
All keep the animated host/props, measured audio and review package. Documentary
cards cap automatic zoom at 2.5% to protect object edges.

With `creative.vary_each_reel: true`, each automatic reel mixes a new coordinated
recipe and saves it in the artifact/history. Storyboards use their name as the
reproducible seed; set `creative.vary_style: false` for fixed styling. A sentence
may override cartoon `prop`, `pose`, `expression` and `side`. Poses and staging
change at every picture boundary; props follow sentence content. Humor gets a
specific cartoon reaction. Incoming slides and dissolves preserve audio timing.

Set project overrides under `editing` or `captions` in `config.yaml`, or per-film
overrides under `creative` in a storyboard:

```json
{"creative": {"preset": "playful-tech",
  "vary_style": false,
  "editing": {"zoom_amount": 0.045, "fade_every": 0, "transition_cycle": []},
  "captions": {"theme": 3, "max_words": 2, "max_chars": 14,
               "width": 820, "y": 1380}}}
```

`transition_cycle: []` plus `fade_every: 0` selects hard cuts throughout.
Otherwise the cycle assigns incoming transitions; presets and mixed styles use
`slide-left`, `slide-right`, `dissolve`, `cut` or `fade-in`.
`transition_seconds` accepts 0.067–0.35 (default 0.18), capped inside the shot.
These use the previous shot's final frame during the incoming reveal, rather
than stretching the timeline. The first frame is always immediate by default.
`zoom_amount` accepts 0–0.12;
`theme` accepts 0–5. Caption groups accept 1–4 words and 8–30 characters;
`width` accepts 400–900 pixels and `y` accepts 1300–1450. These are local layout
guardrails, not universal platform safe zones. Text still fits its actual font
and widest entrance animation. Check the phone-size preview for UI collisions.
Resolved settings are saved as `production.editing_settings` and
`production.caption_settings` in each new artifact.

Caption overrides also accept `font_name` (one of the four bundled fonts),
`accent_hex` (`#RRGGBB`), `entrance` (0–5), and `pattern` (`outline`, `box`,
`shadow`). Run `python -m src.creative catalog --count 1000 --output
out/style-catalog-1000.json` for a reproducible library of distinct combinations.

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

Per sentence, reuse `motion` (`push`, `pull`, `hold`), `zoom_amount` (0–0.12), `transition` (`cut`, `fade-in`,
`dip`), `effect` (`none`, `focus`, `impact`) and `crop_position` (`[x,y]`, 0–1).
The crop position chooses the available left/top, center or right/bottom crop;
it does not stretch the image or recover detail outside the source.
Camera curves work on images and footage; `hold` removes added camera movement
while keeping a video's original action and narration timing.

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
