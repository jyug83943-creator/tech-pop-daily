# Shorts rules and where code enforces them

Source: the `youtube` skill (`references/shorts-playbook.md`, `retention-scripting-guide.md`, `seo-playbook.md`, `sub-skills/hook.md`, `sub-skills/shorts.md`). The numbers are constants in `src/shorts_playbook.py`; if a value here disagrees with the code, the code is right.

| Rule | Value | Enforced in |
|---|---|---|
| Title length | 20-40 characters, 4-6 words, keyword first, no hashtags | writer prompt; `title_ok`; `quality_score`; `clean_title` |
| Hook length | 5-12 words, spoken in under 3 seconds | writer prompt; `hook_ok`; `predict` |
| Scene change | A new picture at least every ~3 seconds | writer prompt; `predict` flags scenes over 5s |
| Hook mechanism | One of 5: shock/contradiction, problem/agitation, story open, curiosity gap, proof first | `hook_mechanism` (stable per topic) in the writer prompt |
| Loop | Closing line echoes the hook so a replay feels natural | writer prompt; `loop_echo` tip |
| Length | ~13-15s punchy or 48-60s long; 30-45s is the dead zone; 15-60s sweet spot | `length_zone`; tip in the log; `review` word-count finding |
| Description lead | Keyword and promise in the first 125 characters | writer prompt; `keyword_in_lead` tip |
| Hashtags | 1-5, at most 60 characters, `#shorts` first | `hashtag_line` |
| Pinned comment | Closing question or an opinion prompt | `pinned_comment` (saved in the JSON, pinned by hand) |
| Music | Synthesised, so no 50% licensed-track revenue share | `music.py` |
| Shorts RPM | $0.01-$0.07 per 1,000 engaged views, finance up to $0.30 | `SHORTS_RPM` (planner notes) |

## The pre-upload check

`shorts_playbook.predict(script, durs, total)` returns `status` (`PASS` or `WARN`), `risks`, `fixes`, `notes`, `seconds` and `length_zone`. It deliberately gives reasons, not a made-up viewed-vs-swiped percentage: only YouTube Analytics can give the real number, so compare the log with Studio after a few days.

`risks` change the status. `notes` are advice that never blocks an upload.
