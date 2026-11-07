# Growth workflow from the user's complete brief

The user supplied ScaleLab's “41 tips”, vidIQ's optimization article, Metadata
Reactor's 2026 guide and a ViiTor growth article. They overlap on hooks, mobile
composition, tight editing, captions, sound, metadata, regular publishing and
learning from results. Their exact duration, hashtag, monetization and algorithm
claims differ; do not turn those claims into guaranteed performance thresholds.

## Applied in this project

| User request | Implementation |
|---|---|
| Strong hook / opening image | Source-backed hook prompt; no opening fade in the default edit; first-frame contact-sheet sample. |
| Phone-friendly, sharp output | 1080×1920, 30 fps, full-object source framing, measured font fitting, CRF 18. |
| Animation in every new video | Enabled cartoon kit, expressive host, animated 3D device, captions, cards, progress bar and image pushes/pulls. |
| Transitions and effects | Per-shot cut/fade-in/dip and focus/impact controls, all before captions. |
| Real images and clips | Wikimedia Commons/NASA with source/license/credit records and a reusable library; optional existing Pexels key. |
| Sound | Synthesized music and narration-timed whoosh/reveal cues; measured voice-preserving level mix. |
| Honest SEO | Keyword-led description, clear title, focused maximum of three hashtags. Preferred title overlap is 30–40 characters; current accepted range remains in the playbook. |
| Loop / payoff | Prompt direction and a twice-through editorial review. Word echo is a heuristic, not proof of a seamless loop. |
| Consistent posting | Existing three daily IST slots remain in the workflow; quality failures can skip a slot. |
| Outliers / testing | Same-age engaged-view cohort ratios, retention and subscriber conversion in `src/performance.py`; experiment/variant/control fields. |
| Pre-publish quality | Full video/audio decode, dimensions/fps/duration checks, LUFS/peak measurement, beat sheet and contact sheet. |

## Work that depends on actual platform state

- Trending audio: choose an appropriate platform audio track in that platform's editor; do not download an arbitrary popular song into automated exports.
- Related Video, themed playlists and channel presentation: choose actual relevant channel content in Studio. Saved suggestions do not mean account changes were made.
- Audience responses and collaborations: use real comments and explicit communication authorization. Do not generate pretend engagement.
- Competitor/outlier research: use actual observed videos and dated metrics when available. The pasted vidIQ article does not connect a vidIQ account or provide live analytics.
- Monetization and current platform limits: check official platform sources before advising or changing behavior. Do not estimate income from generic RPM claims.

## A useful experiment

The latest brief focuses the niche on the surprising reasons everyday technology
looks and works this way, with humor as the signature. The local measurement
sheet currently lacks retention values, so this is an editorial hypothesis.
The [official YouTube discussion of Shorts storytelling](https://blog.youtube/creator-and-artist-stories/youtube-shorts-deep-dive/)
supports immediate hooks and compact mini-stories, not a guaranteed winning niche.
Primary starting points in the idea bank include the
[Bluetooth name history](https://www.bluetooth.com/about-us/bluetooth-origin/),
[DENSO's QR-code history](https://www.qrcode.com/en/history/) and
[Cambridge's coffee-camera timeline](https://www.cl.cam.ac.uk/coffee/qsf/timeline.html).
These are research leads; the writer still verifies its actual source text.

Style variety is now the user's default product direction. For a controlled
retention experiment, freeze a recipe and vary only the intended variable; do
not claim a changed font, voice and joke isolate the effect of the hook.

`assets/apollo_hook_experiment.json` proposes four source-consistent six-word hooks.
Keep title, footage, narrator, caption package and posting context comparable; record
any resulting duration differences. Render each as a uniquely named draft so voice
caches cannot be confused. Select a variant deliberately; do not publish four
near-identical Shorts automatically. Compare 48-hour and 7-day observations at the
same age and preserve unknown values.
