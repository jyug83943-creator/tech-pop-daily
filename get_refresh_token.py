"""ONE-TIME helper, run on your own computer (not in GitHub).

1. Put the OAuth client file you downloaded from Google Cloud next to this
   script and name it client_secret.json
2. pip install google-auth-oauthlib
3. python get_refresh_token.py              (upload token)
   python get_refresh_token.py --analytics  (read-only analytics token for src.performance)
4. A browser opens -> sign in with the Google account that owns the channel ->
   pick the Mind Pop Facts channel -> Allow.
5. Copy the three values it prints into your GitHub repo secrets.
"""
import sys

if "--comments" in sys.argv:
    from authorize_comments import main
    main()
    raise SystemExit(0)

import json
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

# --analytics: separate read-only token for src/analytics.py; the upload token keeps upload scope only.
ANALYTICS = "--analytics" in sys.argv
SCOPES = (["https://www.googleapis.com/auth/yt-analytics.readonly"] if ANALYTICS
          else ["https://www.googleapis.com/auth/youtube.upload"])

secret_file = Path(__file__).with_name("client_secret.json")
if not secret_file.exists():
    raise SystemExit("client_secret.json not found next to this script.")

flow = InstalledAppFlow.from_client_secrets_file(str(secret_file), SCOPES)
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
info = json.loads(secret_file.read_text())
client = info.get("installed") or info.get("web") or {}

print("\nAdd these as GitHub secrets (Settings -> Secrets and variables -> Actions):\n")
if ANALYTICS:
    print(f"YT_ANALYTICS_CLIENT_ID      = {client.get('client_id')}")
    print(f"YT_ANALYTICS_CLIENT_SECRET  = {client.get('client_secret')}")
    print(f"YT_ANALYTICS_REFRESH_TOKEN  = {creds.refresh_token}")
else:
    print(f"YT_CLIENT_ID      = {client.get('client_id')}")
    print(f"YT_CLIENT_SECRET  = {client.get('client_secret')}")
    print(f"YT_REFRESH_TOKEN  = {creds.refresh_token}")
print("\nKeep these private. Never commit client_secret.json.")
