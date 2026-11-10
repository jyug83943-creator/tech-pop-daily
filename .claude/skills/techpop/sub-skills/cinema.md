# Cinema: long films drawn in code, cut into Shorts

`src/cinema.py` + `assets/cinema/engine/` make a cinematic long-form film with no stock footage and
no AI video. Every frame is drawn on an HTML canvas, the voice is Kokoro, and the score and sound
effects are synthesised in numpy. Each part of the film is then re-rendered as a vertical Short with
its own 9:16 camera. The Shorts are re-framed, not cropped.

## The style contract (keep it when writing or editing a story)

- One world, one continuous camera move. Nothing cuts. The camera glides, pushes in, pulls back to
  travel and dives in again. Moves use quintic easing, and holds keep drifting toward the next target.
  The camera adds handheld sway, motion blur on fast moves, grain, bloom and a vignette.
- Real public-domain photos and documents drop onto the desk as prints and papers, placed where the
  story happens. Drawn items (cards, clock, phone, schematics) carry only story text.
- One idea per line. Each beat names ONE hero (`focus`) and everything else dims.
- A phrase appears on screen once. If the narrator says it, show it on a real document OR type it,
  never both. Body copy is soft grey lines. Hero type is big enough to read on a phone in one second.
- Visual moments land on the spoken word: `"at": "<word in the line>"`. Validation fails if the word
  is not in the line.
- Facts come only from the sources listed in the story. Quotes are verbatim. `fact_notes` maps each
  claim to its source.

## Workflow

1. Research. Get the facts from Wikipedia or another sourced page, and get the photos from Wikimedia
   Commons (public domain / CC BY / CC BY-SA only; record the credit). Save the photos in
   `assets/cinema/<slug>/`.
2. Write `assets/cinema/<slug>/story.json`. Copy the shape of `bug-1947`: items (world layout), beats
   (`text`, `part`, `focus`, `drop`, `cues`), parts (one Short each, every part ends on a cliffhanger),
   sources, credits.
3. `python -m src.cinema <slug> --beats` writes the voice and `out/cinema/<slug>/beats.md`
   (time → narration → hero → cue). Read it.
4. `python -m src.cinema <slug> --stills` writes `qa/film-beats.jpg`, `qa/film-moves-*.jpg` and
   `qa/shortN-beats.jpg`. Open every sheet. Fix clutter, small type, overlaps, empty frames before
   a drop, and moves that jerk.
5. `python -m src.cinema <slug>` renders `<slug>-film.mp4` (2560x1440) and `<slug>-shortN.mp4`
   (1080x1920). The log prints a motion report (max px/frame, dead-stop frames, jerk frames).
6. `python -m src.cinema <slug> --upload` uploads the film. Short 1 goes live, and later parts are
   scheduled a day apart at 14:37 UTC. Each Short description links to the film.
   The `cinema.yml` workflow does steps 4–6 every Saturday for the next unposted story.

## Cue reference

`circle`, `underline` (rect + `until`), `highlight` (rect + `until`, sweeps with the words), `stamp`
(`text`, `u`, `v`, `size`, `rot`), `mark` (handwritten `?`), `type` (strip text), `write`
(blueprint figure), `click` (relay), `thread` (`to` item + rect), `spin` (clock), `notify` (phone).
On vertical frames, a wide photo region is read with a pan in reading order instead of being shrunk.
