# Setup checklist (about 20 minutes, all free) – do in this order

## A. Gemini key (writes the scripts)
1. Open https://aistudio.google.com and sign in with Google.
2. Click "Get API key" -> "Create API key". Copy it. (= GEMINI_API_KEY)

## B. Pexels key (stock videos/photos) – optional but recommended
1. Open https://www.pexels.com/api and sign up (free).
2. Copy your API key. (= PEXELS_API_KEY)

## C. YouTube permission (one time)
1. Open https://console.cloud.google.com -> create project "tech-shorts".
2. APIs & Services -> Library -> search "YouTube Data API v3" -> Enable.
3. Google Auth Platform / OAuth consent screen -> External -> fill app name + your email -> Save.
   Then Audience -> "Publish app" (so it does not expire every 7 days).
4. Clients -> Create client -> Desktop app -> Download JSON -> rename to client_secret.json
   and put it in this folder (next to get_refresh_token.py).
5. In a terminal inside this folder run:
       pip install google-auth-oauthlib
       python get_refresh_token.py
   Sign in with the Google account that owns your YouTube channel. Click Advanced -> Continue -> Allow.
6. It prints 3 values: YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN. Copy them.

## D. GitHub (the free server that runs it daily)
1. Create a PRIVATE repo named tech-shorts at https://github.com/new
2. Upload this whole folder (do NOT upload client_secret.json – .gitignore already blocks it).
   With git installed:
       git init
       git add .
       git commit -m "Tech Pop Daily"
       git branch -M main
       git remote add origin https://github.com/YOURNAME/tech-shorts.git
       git push -u origin main
3. Repo -> Settings -> Secrets and variables -> Actions -> New repository secret.
   Add: GEMINI_API_KEY, PEXELS_API_KEY, YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN

## E. Test
1. Repo -> Actions -> "Post a Short" -> Run workflow -> UNTICK upload -> Run.
2. When green, open the run -> Artifacts -> download -> watch the video.
3. Run again with upload ticked. It now posts every day by itself.

## F. Later (optional)
- Instagram: needs Business/Creator account + Facebook Page + Meta developer app (secrets IG_USER_ID, IG_ACCESS_TOKEN).
  Until then, download videos from Artifacts and upload to Instagram by hand.
- Affiliate: Amazon Associates India -> put your tag in config.yaml (amazon_in_tag).
- Put your own channel name/handle/email in config.yaml.
- Measurements: run `python get_refresh_token.py --analytics` (read-only YouTube Analytics access) and add
  YT_ANALYTICS_CLIENT_ID, YT_ANALYTICS_CLIENT_SECRET, YT_ANALYTICS_REFRESH_TOKEN as secrets. The daily
  "Measure published Shorts" workflow then fills data/performance/metrics.csv. "Stayed to watch" still comes from Studio.
  If Google refuses the consent screen, add the YouTube Analytics API to your Google Cloud project first.
