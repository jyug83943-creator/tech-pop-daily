# Mind Pop Facts: automated YouTube Shorts engine

This engine posts **5 fact Shorts a day** and costs nothing to run. It runs on GitHub's free servers, so your computer can stay off.

Each run does the following:

1. **Picks a topic.** It rotates through 26 categories (animals, space, history, the human body, food, science and more) and 4 video formats.
2. **Writes the script with Google Gemini (free tier).** The script only uses facts from the real Wikipedia article. The code also checks that each claim has a quote that really appears in that article. If a check fails, the engine uses one of 24 hand-checked backup facts.
3. **Records the voiceover with Kokoro.** Kokoro is a free, open-source neural voice that runs on the GitHub server.
4. **Adds visuals.** It uses vertical stock video from **Pexels** (free licence). If Pexels has nothing, it uses Wikipedia photos. If those fail too, it shows animated emoji scenes.
5. **Composes new background music for every video.** The music is copyright-free, so Content ID can't flag it.
6. **Renders a 1080×1920 video** with word-by-word captions, a headline, a progress bar, your @handle and a logo end card.
7. **Uploads to YouTube** with a title, description, tags and hashtags. It also saves the topic so it is never repeated.

---

## 1. Set up the channel (10 min)

1. Go to YouTube, choose **Create a channel**, name it **Mind Pop Facts** and pick the handle **@MindPopFacts**. If that handle is taken, try @MindPopDaily or @TheMindPop, and update `handle` in `config.yaml`. While you're in `config.yaml`, put your email in `contact_email`. Wikipedia asks automated tools to include one.
2. In **YouTube Studio**, go to **Customization → Branding** and upload these files:
   - Picture: `branding/logo_800.png`
   - Banner: `branding/banner_2560x1440.png`
   - Video watermark: `branding/watermark_300.png`
3. Copy the description and keywords from `branding/channel_about.txt` into **Customization → Basic info**.
4. Verify your phone number under **Studio → Settings → Channel → Feature eligibility**. This unlocks higher upload limits.

## 2. Get 2 free API keys (5 min)

| Secret name | Where to get it |
|---|---|
| `GEMINI_API_KEY` | https://aistudio.google.com → **Get API key** |
| `PEXELS_API_KEY` | https://www.pexels.com/api → sign up → your key |

## 3. Give the engine permission to upload to YouTube (10 min, one time)

1. Go to https://console.cloud.google.com and create a new project, for example `mindpop-shorts`.
2. Go to **APIs & Services → Library**, search **YouTube Data API v3** and click **Enable**.
3. Go to **Google Auth Platform → Branding / OAuth consent screen**:
   - Choose **External**, enter an app name and your email, then save.
   - Under **Audience**, click **Publish app** so the status becomes **In production**.
   - ⚠️ Don't skip this step. If the app stays in "Testing", the login expires every 7 days and uploads stop.
4. Go to **Clients → Create client → Desktop app**. Download the JSON file and rename it `client_secret.json`.
5. On your computer, put `client_secret.json` next to `get_refresh_token.py` and run:
   ```bash
   pip install google-auth-oauthlib
   python get_refresh_token.py
   ```
6. In the browser that opens, sign in with the account that owns the channel. Google will warn **"Google hasn't verified this app"**. That is normal because the app is yours. Click **Advanced → Continue → Allow**.
7. The script prints three values: `YT_CLIENT_ID`, `YT_CLIENT_SECRET` and `YT_REFRESH_TOKEN`. Copy them.

## 4. Put it on GitHub (5 min)

1. Create a **private** repository on GitHub and push this folder to it:
   ```bash
   git init && git add . && git commit -m "Mind Pop Facts engine"
   git branch -M main
   git remote add origin https://github.com/<you>/mindpop-shorts.git
   git push -u origin main
   ```
2. In the repo, go to **Settings → Secrets and variables → Actions → New repository secret**. Add these 5 secrets:
   `GEMINI_API_KEY`, `PEXELS_API_KEY`, `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`
3. Do a test run without uploading. Go to **Actions → Post a Short → Run workflow**, untick **Upload**, and run it. When it finishes, download the video from the run's **Artifacts** and watch it.
4. Do a test run that uploads. Run the workflow again with **Upload** ticked. The video should appear on your channel.
5. You're done. From now on it posts at **06:47, 11:47, 16:47, 19:47 and 22:47 IST** every day.

> Tip: For the first day, set `privacy: private` in `config.yaml`. Check a few uploads, then switch it to `public`.

---

## Customise

All settings are in `config.yaml`:

- **Voice**: set `kokoro_voice` to one of `af_heart` (default), `af_bella`, `am_michael`, `am_fenrir`, `bm_george` or `bf_emma`. You can also set `engine: edge` to use Microsoft Edge voices instead.
- **Speed**: `speed: 1.08` by default.
- **Music**: drop your own `.mp3` files into `assets/music/` (for example from the free YouTube Audio Library). If the folder is empty, the engine composes a new track for each video.
- **Topics**: edit the `categories` and `formats` lists.
- **Posting times / number per day**: edit the `cron` lines in `.github/workflows/shorts.yml`. Each line is one video. The times are in UTC, so subtract 5:30 from IST.
- **Rebrand**: change the name in `branding/make_branding.py` and rerun it. It needs `pip install playwright` and `playwright install chromium`.

### Run it on your own computer

You need Python 3.10+ and ffmpeg.

```bash
pip install -r requirements.txt
python -m src.download_models
python -m src.main --no-upload                                  # full online run, video goes to out/
python -m src.main --offline --fact-id octopus-hearts --no-upload   # works with no internet / keys
```

## What it costs

Nothing, as long as you stay inside the free limits:

- **GitHub Actions:** about 4–5 min per video, so roughly 750 min/month. Private repos get 2,000 free minutes a month.
- **YouTube API:** uploads have their own free daily allowance, which is plenty for 5 a day.
- **Gemini free tier:** about 2–6 calls per video. If you hit the limit, the engine switches to the backup facts automatically.
- **Pexels:** about 10–20 requests per video. The free limit is 20,000 a month.

## Good to know

- **Monetisation.** Since July 2025, YouTube's *inauthentic content* policy can block monetisation for mass-produced, template-looking videos. The engine already varies formats, music and visuals and keeps the facts sourced. You'll still do better in the Partner Program review if you watch your Shorts weekly, delete weak ones, and sometimes post something with your own voice or edits. If you're worried, post 2–3 a day instead of 5.
- **Accuracy.** Online scripts must quote Wikipedia for every claim. A quick weekly skim is still a good habit.
- **GitHub timing.** GitHub's scheduler can run 5–30 minutes late at busy times. Each run commits `data/history.json`, which also stops GitHub from pausing the schedule.

## Troubleshooting

| Error in the Actions log | Fix |
|---|---|
| `invalid_grant` | Your consent screen is still in **Testing**, or access was revoked. Publish the app, rerun `get_refresh_token.py` and update `YT_REFRESH_TOKEN`. |
| `quotaExceeded` / `uploadLimitExceeded` | You hit a daily limit. Wait 24 h. New channels have lower limits, so verify your phone. |
| `Online writer failed … Using a hand-checked fallback fact` | Gemini was busy or hit its limit. The video still gets made. |
| Video is all emoji scenes | `PEXELS_API_KEY` is missing or wrong. |

## Files

```
config.yaml                    all settings
.github/workflows/shorts.yml   the 5-a-day schedule
src/main.py                    runs one video end to end
src/script_gen.py              Gemini + Wikipedia writer and fact check
src/tts.py                     voiceover and word timings
src/visuals.py                 Pexels / Wikipedia / emoji scenes
src/music.py                   music composer
src/captions.py                animated captions
src/render.py                  ffmpeg video assembly
src/upload.py                  YouTube upload
assets/fallback_facts.json     24 hand-checked backup facts
branding/                      logo, banner, watermark, channel text
get_refresh_token.py           one-time YouTube login helper
```

Fonts: Poppins and Anton (SIL Open Font License, included). Voice: Kokoro-82M (Apache 2.0).
