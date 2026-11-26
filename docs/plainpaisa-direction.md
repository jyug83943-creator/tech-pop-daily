# PlainPaisa reference and Tech Pop Daily direction

Requested reference: https://www.youtube.com/@PlainPaisa
Research date: 21 November 2026. Keep this reference across future briefs.

## Evidence and limits

The fetched channel Videos page contained 19 entries. This is the returned
page, not a claim about the channel's complete upload history. Titles include
"What If 1 Rupee Became 1 Dollar Tomorrow?", "Who Really Controls Your Money?"
and "What If India and China Cut All Trade Tomorrow?". Question titles,
counterfactuals and personal consequences are observable packaging choices.
The sampled rupee video runs 8:39:
https://www.youtube.com/watch?v=-3nY2_Pdg9I

Public automatic captions and the video's own chapter metadata show:

| Time | Observed story function |
| --- | --- |
| 0:00-0:14 | Invites a thought experiment and makes it concrete with purchases. |
| About 0:14-0:28 | Reverses the attractive first impression and introduces household stakes. |
| About 0:28-0:34 | Opens a second question about changing the currency unit. |
| 1:20 | Chapter: consequences for jobs and household income. |
| 2:43 | Chapter: historical explanation of the rupee's movement. |
| 5:13 | Chapter: central reframe about the meaning of the number. |
| 6:28 | Chapter: what would change the underlying situation. |
| Final seconds | Specific discussion question, subscription appeal, related video. |

These are structural observations, not independent verification of the video's
economic numbers, predictions or causal claims. Automatic captions can contain
errors. Local research artifacts live in ignored `data/reference/`; do not
redistribute the reference footage, captions or full transcript in our videos.

A downloaded 360p analysis copy was inspected with a 15-frame opening contact
sheet sampled every three seconds and an overview sampled every twenty seconds.
Observed visual choices: recurring cartoon people in room/street/work settings;
phone screens that put abstract numbers into a household context; the same
exchange-rate board returning as a visual anchor; foreground labels and large
comparison numbers; scene props such as a sealed envelope that carry an open
question. A thought-experiment label is visible in the sample. These observations
support scene-based explanation and object continuity. Sparse frame sampling does
not establish exact transition timing, full motion quality or sound balance.

## Visual and story teardown, 22 November 2026

The channel had 2.06K subscribers and 38 videos (8-11 min, 16:9). The best performers were what-if questions:
"What If the British Never Ruled India?" (11:07, 219K views), "What If 1 Rupee Became 1 Dollar Tomorrow?"
(172K) and "What If India Became a DICTATORSHIP Like China?" (79K). Most other uploads had under 5K views.
Its banner says "Big ideas. Plainly explained. Money, facts, what-ifs". Descriptions list chapters, key numbers,
about 20 sources, a historians-disagree note, Kevin MacLeod music credits and "Narration: AI voice".

Frames sampled from the 219K video showed:
- Flat vector art with no outlines, a muted warm sepia palette, and soft gradient skies.
- Simple cartoon people, crowds of repeated figures, and props that carry the idea (cannons, cloth bales,
  ballot boxes).
- Information cards: a cream place-and-date lower third with a red edge ("PLASSEY, BENGAL · 23 JUNE 1757"),
  a dark era badge with a gold year ("1800s MACHINE CLOTH"), a hazard-striped "SPECULATION" tag on
  counterfactual sections, and full-screen maps with coloured regions.
- One visual metaphor planted in the cold open (a railway lever at "1757 PLASSEY" with signs for each
  outcome) and paid off in the final chapter. Dark, desaturated, quiet scenes for tragedy.

The transcript structure was:
1. A big comparison number as the cold open, then the what-if question and its stakes.
2. A planted device with an open loop ("Later in this video, we go back and pull that lever").
3. Analogies for the mechanism ("a foreign company opens a shop on your street…").
4. Chronological chapters with place/date stamps and "here's the twist" or "here's a strange fact" turns.
5. A myth check that tests one claim at a time and ends each on a verdict (mostly false / half true).
6. Both sides and ranges: "estimates run from X to Y", "historians still argue".
7. A mid-roll subscribe ask, then the experiment with labelled speculation and worst-case and best-case tracks.
8. An honest answer, a comment question and a link to the next video.

## Explainer look in this repo

`python -m src.film xerox-parc-what-if` renders the format as a vertical Short with the flat 2D engine under a
muted warm grade (`assets/cartoon-kit/film/explainer.js`). Story files live in `assets/explainers/`, outside
the weekly tale queue, and set `"format": "explainer"`. The format enforces:
narrator-only beats (real people are illustrations and are never quoted), required `sources` (title + url),
scene `place` / `era` / `era_sub` / `tag` (SPECULATION, THOUGHT EXPERIMENT, ESTIMATE, DEBATED), beat
`stat` ({value, label} big-number card with count-up) and `verdict` (TRUE … FALSE stamp that lands on the
spoken verdict). It opens on a question title card ("TECH POP EXPLAINS") and closes on THE ANSWER with the
`question` as CTA and pinned comment. The description lists chapters, key numbers and sources, followed by the
education/speculation note and the AI disclosure. Keep each film under 175 s, or pass `--long`. Put a question or
turn at least every 90 s; the film log prints a `retention tip` when one is missing.

## Original adaptation

Keep our technology identity: familiar device -> tempting first guess ->
visible mechanism -> consequence -> specific answer. Let a viewer follow one
object through the story. Use original characters, words and illustrations.
Label thought experiments, distinguish assumptions from documented history,
and verify our own claims against primary sources before narration.

For Shorts, fit one question into the existing 22-30 second target. Open in
under three seconds, give one useful clue, turn, answer and short device joke.
Use 1.5-3 second visual beats without cutting away before evidence is readable.
Each Short must answer its own hook; a linked long video can go deeper.

For long videos, initially plan 6-10 minutes in 16:9, with actual length decided
by verified material and recorded voice. A working eight-minute outline:

| Planning window | Purpose |
| --- | --- |
| 0:00-0:25 | Concrete cold open, consequence and clear promise. |
| 0:25-1:15 | First everyday example; identify the question and assumptions. |
| 1:15-2:30 | Show the mechanism one step at a time. |
| 2:30-4:00 | Test the first guess with documented evidence. |
| 4:00-5:30 | Complication or historical decision; answer the next question. |
| 5:30-7:15 | Resolve the mechanism and show practical consequences. |
| 7:15-8:00 | Pay off the opening, acknowledge limits, ask one related question. |

These windows are our proposed recipe, not measured PlainPaisa edit timings.
Offer a new useful question or turn every 45-90 seconds; never add empty suspense
or pad a short source to reach a duration. Draft three standalone Shorts from
three different mechanisms in each long-video research bundle.

## Proposed visual and audio grammar

Use the shared Python/FFmpeg system and `src.creative` recipes. Each beat records
narration, claim/source, visual, emphasis, camera, transition and audio cue.
Show mechanisms with an animated host and schematic props, alongside licensed
evidence where relevant. A camera move should reveal a relationship or detail.
Give the host a task: scan a label, follow a signal, compare two gauges or move
an object. Build scenes around that task instead of using a host as decoration
over unrelated footage. Return to the same hero object when a question resolves.
Use match cuts for the same object, directional reveals for movement, and a
quiet hold for documents or diagrams that need reading. Reserve impact effects
for a real reversal. Keep full-screen imagery and word-timed captions legible.

Keep one coordinated visual and voice identity inside a video; vary fonts,
palette, entrances, staging and narrator across reels with
`creative.vary_each_reel`. Retain measured voice-led music and SFX. Review the
actual MP4 and contact sheet, including the hook, cuts, captions and payoff.
The above combines sampled observations with our design proposal; exact reference cut-rate, typography and
audio levels require a visual and audio teardown, not title metadata.

## Production handoff

`assets/plainpaisa_concepts.json` contains original long-video concepts and
standalone Short angles. They are research leads, not verified scripts or
render-ready storyboards. Use the primary research starting points listed there;
record exact supporting passages and source-media licenses before production.

Automatic Short writing and its editor pass both read
`content_strategy.storytelling_rules` from `config.yaml`. Those rules influence
story craft without replacing the existing word budgets or evidence checks.
Long-video concepts require a timed, sourced storyboard in the existing pipeline;
this document does not enable a new automatic long-video publishing job.

Compare 48-hour and seven-day retention and engagement against comparable
channel videos. Track hook retention, average percentage viewed, meaningful
comments and the long video's early drop-offs; do not claim a winning style
without observed results.
