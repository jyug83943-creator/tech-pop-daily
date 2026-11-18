# Presenter videos (your face, your voice)

Face-cam Shorts and long videos for conspiracy checks, banned cartoons, cancelled shows,
mysteries, anime and One Piece theories, movie recommendations and series reviews.
The presenter is the creator's own webcam recording. Each new script is lip-synced onto it, the
room behind is swapped for an animated set, and the narration uses a clone of the creator's voice.

## Pieces

| Step | Code | Model |
|---|---|---|
| Base clip: 25 fps frames, face boxes, person mattes | `src/presenter/avatar.py` `prepare()` | rembg `u2net_human_seg`, Wav2Lip's s3fd |
| Prop cleanup (wall clock behind the head) | `assets/presenter/presenter.json` `exclude` | static-plate difference |
| Usable stretches of the clip (no hand over mouth) | `presenter.json` `keep` → `avatar.frame_order()` | switches stretch at each beat, under the punch-in |
| Voice clone | `avatar.speak()` | F5-TTS v1 Base, reference `assets/presenter/voice_sample.wav` |
| Lip-sync | `avatar.lipsync()` | Wav2Lip GAN |
| Sets (8 animated backgrounds) | `src/presenter/sets.py` | drawn in code |
| Cards, captions, chip, progress bar | `src/presenter/overlay.py` | - |
| Compose, sound design, render | `src/presenter/make.py` | ffmpeg |
| Long-form thumbnail from the photo | `src/presenter/thumbs.py` | `assets/presenter/me_cutout.png` |
| Scripts for every niche | `src/presenter/writer.py` | Gemini (`GEMINI_API_KEY`) |

The heavy models live in `models/avatar/` (gitignored), next to their own venv
(`models/avatar/venv`, created with `--system-site-packages`) so F5-TTS's newer packages stay out
of the main pipeline.

Face/voice reference media and extracted frames in `assets/presenter/` are local,
gitignored inputs. Keep `webcam_ref.mp4`, `voice_sample.wav`, and `me.jpg` there on
the rendering machine; code, scripts and recording settings are versioned.

## Make videos

```powershell
# write scripts (needs GEMINI_API_KEY)
python -m src.presenter.writer --list
python -m src.presenter.writer conspiracy --count 3
python -m src.presenter.writer one_piece --topic "Elbaph arc explained" --long
python -m src.presenter.writer one_piece --topic "chapter 1170 spoilers" --notes my_chapter_notes.txt

# render (quick look first, then full)
models\avatar\venv\Scripts\python -m src.presenter.make assets\presenter\scripts\<slug>.json --seconds 10
models\avatar\venv\Scripts\python -m src.presenter.make assets\presenter\scripts\<slug>.json
```

Output: `out/presenter/<slug>/<slug>.mp4`, `cover.jpg`, `thumbnail.jpg` (long only) and
`upload.json` (title, description with sources and AI disclosure, tags, pinned comment).

New chapters and spoilers: the model does not know this week's chapter. Paste a summary you
checked into a text file and pass it with `--notes`. The writer may only use those notes for
recent events.

## Sets

`conspiracy` evidence board · `banned` CRT vault with hazard tape · `anime` twilight city ·
`grandline` sunset sea · `cinema` theatre · `neon` synthwave grid · `mystery` foggy forest ·
`studio` creator room. A script sets one default (`"bg"`), and any beat can switch (`"bg"` on the
beat), with a crossfade and a whoosh.

## Better results (optional)

The current build is tuned to the one clip and one photo there are. If newer recordings ever turn up:

- **Voice:** `voice_sample.wav` is 12 s of counting, so the clone's pacing is flat. Record 20-60 s of
  normal talking (story tone, one take, quiet room), save it as `assets/presenter/voice_sample.wav`,
  and delete `voice_sample.txt` so it is transcribed again.
- **Face clip:** record 20-30 s looking at the lens, talking naturally, against a plain wall, in good
  front light. Use 1080p if the camera has it. Replace `webcam_ref.mp4`. The cache rebuilds
  automatically. Remove the `exclude` entry if nothing is behind your head.
- **Disclosure:** voice and lips are synthetic. `upload.json` sets `altered_content: true`. Tick
  YouTube's "altered or synthetic content" box when you upload.
