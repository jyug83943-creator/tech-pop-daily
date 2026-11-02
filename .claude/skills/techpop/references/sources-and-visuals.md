# Sources and visuals

## Where facts come from (`config.yaml`)

- News categories (`kind: news`): articles from the RSS feeds under `sources.rss`, no older than `sources.news_max_age_hours` (72). Currently The Verge, Ars Technica, GSMArena, TechCrunch, Tom's Hardware, Android Authority and 9to5Mac. The article page is opened and only its text is used.
- Evergreen categories (`kind: wiki`): an English Wikipedia article chosen by Gemini from suggestions, seeded with `content_strategy` leads and the idea bank.
- Fallback: `assets/fallback_tech.json`, hand-checked facts used when the online writer fails (`fallback.max_category_tries` attempts first).

Add a feed by appending its URL to `sources.rss`. Add a category by adding `{ name, kind }` to `categories`; flags `rumour`, `finance`, `people` and `origins` change the writer prompt. A new category name should also contain a tag used in `assets/idea_bank.json` if it should get leads.

## Visuals (`visuals.order`)

Pexels video, Pexels photo, Unsplash, Wikimedia Commons, Wikipedia images, then an animated gradient with an emoji. Keys: `PEXELS_API_KEY`, optional `UNSPLASH_ACCESS_KEY`; Commons and Wikipedia need none. The writer gives each sentence a literal `visual` search phrase; `quality_score` rewards distinct phrases. Offline mode skips every provider and uses the gradient.

Credits for every picture are collected in `main.py` and appended to the YouTube description.
