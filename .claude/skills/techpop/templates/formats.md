# Video formats

The 10 formats in `config.yaml` (`formats`). The engine rotates through them. Hook mechanism and title pattern are what `src/planner.py` suggests for each; the writer may adapt them to the source.

| Format | Brief | Hook mechanism | Title pattern |
|---|---|---|---|
| breaking tech | Open with the news in one line, why it matters to a normal person, what to watch next. | proof first | [Product]: [what's new] |
| three things you didn't know | Three surprising facts, the most shocking last. | curiosity gap | 3 Things About [Topic] |
| numbers that break your brain | One or two striking numbers made real with comparisons. | proof first | [Number] [Unit]: [Topic] |
| should you care | What this means for an everyday phone, laptop or job and who should pay attention. | problem / agitation | Should You Care About [Topic]? |
| the twist | Starts normal, then the source-supported twist. | shock / contradiction | [Topic]: The Twist |
| myth versus reality | Common misconception, corrected immediately from the source. | shock / contradiction | [Topic]: Myth or Fact? |
| tiny timeline | Beginning, middle, now, a new revelation at each step. | story open | [Topic] In 30 Seconds |
| hidden reason | Strange result first, cause held back, then revealed. | curiosity gap | Why [Topic] Works Like That |
| then versus now | Earlier version against what changed, only source-supported comparisons. | story open | [Topic]: Then Vs Now |
| surprising tech origin | A familiar technology, one strange documented origin, strongest link last. | curiosity gap | Where [Topic] Really Came From |

Titles stay at 20-40 characters. Fill `[Topic]` with the short name of the subject, never with a claim the source does not make.

Update `FORMAT_PLAYBOOK` in `src/planner.py` if you add or rename a format in `config.yaml`.
