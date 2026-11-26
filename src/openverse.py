"""Openverse (https://openverse.org, WordPress/openverse) search for openly licensed images and audio.

Anonymous access works with a low rate limit. For more requests register an app once
(POST https://api.openverse.org/v1/auth_tokens/register/) and set OPENVERSE_CLIENT_ID and
OPENVERSE_CLIENT_SECRET; the token is fetched and reused here.
"""
import os
import time

import requests

from .common import log, user_agent

API = "https://api.openverse.org/v1"

_LICENSE_NAMES = {"cc0": "CC0", "pdm": "Public Domain Mark", "by": "CC BY", "by-sa": "CC BY-SA",
                  "by-nc": "CC BY-NC", "by-nd": "CC BY-ND", "by-nc-sa": "CC BY-NC-SA", "by-nc-nd": "CC BY-NC-ND",
                  "sampling+": "CC Sampling+", "nc-sampling+": "CC NC-Sampling+"}
# Licences a monetised channel may adapt (crop, re-time, mix) without asking.
REUSABLE = {"cc0", "pdm", "by", "by-sa"}
# No attribution needed: safe for sound effects mixed under narration.
PUBLIC_DOMAIN = {"cc0", "pdm"}

_token = {"value": "", "expires": 0.0}


def _auth_header():
    cid = os.environ.get("OPENVERSE_CLIENT_ID", "").strip()
    secret = os.environ.get("OPENVERSE_CLIENT_SECRET", "").strip()
    if not cid or not secret:
        return {}
    if _token["value"] and time.time() < _token["expires"] - 60:
        return {"Authorization": f"Bearer {_token['value']}"}
    try:
        r = requests.post(f"{API}/auth_tokens/token/", timeout=20, data={
            "grant_type": "client_credentials", "client_id": cid, "client_secret": secret})
        r.raise_for_status()
        body = r.json()
        _token.update(value=body["access_token"], expires=time.time() + float(body.get("expires_in", 3600)))
        return {"Authorization": f"Bearer {_token['value']}"}
    except Exception as e:  # noqa: BLE001
        log(f"  Openverse token failed, using anonymous access: {e}")
        return {}


def license_name(item):
    """'CC BY 2.0', 'CC0 1.0', 'Public Domain Mark 1.0'."""
    code = (item.get("license") or "").lower()
    name = _LICENSE_NAMES.get(code, code.upper())
    version = item.get("license_version") or ""
    return f"{name} {version}".strip()


def reusable(item, public_domain_only=False):
    code = (item.get("license") or "").lower()
    return code in (PUBLIC_DOMAIN if public_domain_only else REUSABLE) and not item.get("mature")


def credit(item):
    creator = (item.get("creator") or "").strip()[:60] or "Unknown"
    source = (item.get("source") or item.get("provider") or "Openverse").replace("_", " ").title()
    return f"{creator} / {source} via Openverse ({license_name(item)}; {item.get('foreign_landing_url', '')})"


def search(kind, query, cfg, **params):
    """kind 'images' or 'audio'. Returns the result list; raises on HTTP errors and rate limits."""
    params = {"q": query, "page_size": 20, "mature": "false", **params}
    headers = {"User-Agent": user_agent(cfg), **_auth_header()}
    r = requests.get(f"{API}/{kind}/", params=params, headers=headers, timeout=30)
    if r.status_code == 429:
        raise RuntimeError("Openverse rate limit")
    r.raise_for_status()
    return r.json().get("results", [])
