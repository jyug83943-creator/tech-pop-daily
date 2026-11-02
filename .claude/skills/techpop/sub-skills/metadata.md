# Metadata package

Title, description, hashtags, tags, pinned comment and Instagram caption for one Short.

## Where it is built

`upload.build_metadata(script, cfg, credits)` in `src/upload.py`, using helpers in `src/shorts_playbook.py`. The result is saved as `meta` in `out/<name>.json`.

## Rules (numbers live in `shorts_playbook.py`)

| Field | Rule |
|---|---|
| Title | 20-40 characters, 4-6 words, main keyword first, honest, no hashtags. `#shorts` is stripped from the title. |
| Description | First 125 characters carry the keyword and the hook promise. Then affiliate line (only with a real tag), source, photo credits, AI-voice note, channel line, hashtags. |
| Hashtags | 1-5, at most 60 characters in total, `#shorts` first, then topic tags. |
| Tags | Topic tags first, then generic tech tags, under 480 characters in total. |
| Pinned comment | The closing question, or "Which part of this surprised you most?". The upload code only saves it in the JSON; pin it by hand. |
| Instagram caption | Title, description, "link in bio" when an affiliate link exists, follow line, then `upload.extra_hashtags` plus up to 3 topic hashtags. The `instagram.max_hashtags` key in `config.yaml` is not read by the code. |
| Cover image | `<video>.jpg`, a still at about 1.5s. Shorts use an auto frame in the feed; the custom image is for the channel page, search and the Reel cover. |

## Hard limits

- Source line stays. Credits stay. AI-voice note stays.
- Stock or company videos keep "Information only. This is not financial advice."
- Rumour categories: the writer prompt requires saying it is a rumour or leak and attributing it to the source.

## Steps

1. Read `meta` and `script` from the output JSON.
2. Check each rule above, including `shorts_playbook.keyword_in_lead`.
3. Propose edits as a diff on `script.title` or `script.description`. Do not invent facts to make a title punchier.
