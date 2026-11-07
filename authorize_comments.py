"""Grant YouTube comment access and save separate credentials directly to GitHub."""
import argparse
import json
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comments", action="store_true")
    parser.add_argument("--github-repo", help="Save comment credentials directly with gh")
    args = parser.parse_args()
    from google_auth_oauthlib.flow import InstalledAppFlow
    secret_file = Path(__file__).with_name("client_secret.json")
    if not secret_file.exists():
        raise SystemExit("client_secret.json not found next to this script.")
    scopes = ["https://www.googleapis.com/auth/youtube.force-ssl"]
    flow = InstalledAppFlow.from_client_secrets_file(str(secret_file), scopes)
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent", timeout_seconds=600)
    if not creds.refresh_token:
        raise SystemExit("Google did not return a refresh token; no secrets were changed.")
    info = json.loads(secret_file.read_text())
    client = info.get("installed") or info.get("web") or {}
    values = {"YT_COMMENTS_CLIENT_ID": client["client_id"], "YT_COMMENTS_CLIENT_SECRET": client["client_secret"],
              "YT_COMMENTS_REFRESH_TOKEN": creds.refresh_token}
    if args.github_repo:
        for name, value in values.items():
            subprocess.run(["gh", "secret", "set", name, "--repo", args.github_repo],
                           input=value, text=True, check=True, capture_output=True)
        print("Google authorization complete. Saved GitHub Actions secret names:")
        print(", ".join(values))
    else:
        target = Path(__file__).parent / ".runtime/comment-credentials.env"
        target.parent.mkdir(exist_ok=True)
        target.write_text("".join(f"{key}={value}\n" for key, value in values.items()), encoding="utf-8")
        print(f"Saved private credentials to {target}. Copy values into GitHub Actions secrets; do not share this file.")


if __name__ == "__main__":
    main()
