# Long 16:9 sketch videos on tech news

Date: 2026-12-08. Status: approved by the owner in chat ("Ok" to the format and approach below).

## Intent and why

The owner wants good, engaging long videos in full-screen 16:9 (not reel ratio) with high-quality animated
sketches. Topics are tech news; money, jobs, selling, communication and self-improvement are the angle taken
on a story ("what does this change for your job or your wallet").

## IPL topics (added 2026-12-08, after the approval above)

The owner also asked for IPL: auction news, buying targets, playing XIs and stats. Builder's reading: IPL is a
second topic beside tech news, in the same format. The IPL 2027 mini-auction is reported for 16 December 2026
in Goa (confirm on iplt20.com before narrating it), so the first video is an IPL auction preview.

- Buying targets and predicted XIs are our guesses: tag the scene SPECULATION.
- Stats come from a listed source and carry the date they were read.
- No IPL or team logos, official photos or match footage. Players appear as names, never as likenesses or quotes.
- No betting, odds or fantasy-team tips.
- Later the owner added uncapped players' back-stories, statements and controversies. Only what reliable outlets
  or official bodies have published: statements are reported in indirect speech with the outlet named, a
  controversy gives the record and the other side, and rumours or private-life claims are left out.

## Goals

- 6-8 minutes, 1920x1080, hand-drawn sketch animation, Hinglish narration and captions.
- One big news story per video, told in depth: what happened, how it works, myth vs fact, what the viewer can do.
- Planned cadence: 1 video a week.
- Every fact backed by a listed source.

## Non-goals (first step)

- No automatic writer and no scheduled workflow yet. First prove one video the owner likes.
- No change to the vertical Shorts, tales or serials.
- No presenter or face video.

## Anti-goals

- A vertical film with side bars, or a stretched portrait layout.
- A slideshow: characters and diagrams must move with the narration.
- Financial advice, promised earnings, invented quotes, or unsourced numbers.

## Constraints

- AI voice disclosure stays on.
- Nothing uploads until the owner has watched the preview and said yes.
- Existing vertical renders must come out unchanged.

## Approaches

1. **Extend the explainer engine to 16:9 (picked).** Characters, acting, number cards and verdict stamps exist.
   Cost: the engine is portrait throughout (`film/stage.js` fixes 1080x1920; `film/main.js`, `film/explainer.js`,
   `film/index.html` and `film/render.mjs` assume it), and its backgrounds are flat vector, not sketches.
2. Cinema engine (`src/cinema.py`): already 16:9, but built around archival public-domain prints. Poor fit for fresh news.
3. New Remotion engine: most design freedom, most work.

## Builder's calls (owner may overrule)

- Add a new `sketch` look with its own 16:9 drawing file: paper background, ink lines that draw themselves on,
  diagram scenes (flow, comparison, timeline). Reuse the characters and acting from `stage.js`, with stage size
  and slots set per look. Do not redraw the 12 portrait backgrounds.
- Hinglish follows the project's existing convention (`src/hindi.py`): Hindi in Devanagari, English tech names
  in Latin. Voice: Edge `hi-IN-MadhurNeural`, Kokoro `hm_omega` as fallback. Font: Noto Sans Devanagari.
- Stories are explainer-format JSON (narrator only, `sources` required), outside the `--next` / `--all` queues.
- The first story is written by hand from sources checked on the day it is written.

## Done when

`python -m src.film <story>` writes a 1920x1080 MP4 with Hinglish voice and captions, the contact sheet shows no
clipped text, the test suite passes, and the owner has the preview to watch.
