# Content and safety rules

These keep the channel monetisable and safe. The writer prompt and `validate_script` in `src/script_gen.py` enforce most of them.

## Facts

- Every claim needs an evidence quote that really appears in the fetched source article. No quote, no claim.
- No invented numbers, dates, prices, motives or superlatives. Reject an angle the article does not support.
- Do not assume a popular origin story is true. Prefer an article that can correct the myth.
- Rumour categories: say it is a rumour or leak, attribute it to the source, never present it as confirmed.

## People

- Celebrities and founders only for documented career, business or technology facts.
- No health, family, relationships, scandal or controversy.
- Avoid living people in categories that do not need them.

## Money

- Company and stock videos are information only: "This is not financial advice". No buy, sell or invest wording (`FIN_HYPE` blocks it).
- Affiliate link only with a real Amazon tag, with the disclosure line. Instagram gets "link in bio".

## Platform

- YouTube synthetic-media flag stays on and the description says the voice is AI.
- Avoid violence, tragedy, politics, religion and medical advice. The `BANNED` regex catches violent wording; the writer prompt covers the rest.
- Only free-licence images: Pexels, Unsplash, Wikimedia Commons CC or public domain, Wikipedia. Credits go in the description. No Google Images scraping.
- Wikipedia asks bots to send a contact email: `channel.contact_email` in `config.yaml`.
