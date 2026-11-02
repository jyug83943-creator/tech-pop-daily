"""Idea bank: curated Wikipedia titles to investigate (research leads, never facts).

Used by script_gen (extra leads in the candidate prompt) and planner (calendar slots).
No network.
"""
import json
import random

from .common import ASSETS

BANK_FILE = ASSETS / "idea_bank.json"


def load_bank() -> list[dict]:
    if not BANK_FILE.exists():
        return []
    with open(BANK_FILE, encoding="utf-8") as f:
        return json.load(f).get("ideas", [])


def leads_for(category_name: str, used_topics: set[str], n: int = 4, seed: int = 0,
              prefer_format: str | None = None) -> list[dict]:
    """Up to n unused ideas whose category tag appears in the config category name (stable shuffle by seed).

    prefer_format puts ideas written for that video format first.
    """
    name = category_name.lower()
    pool = [i for i in load_bank()
            if i["category"].lower() in name and i["article"].lower() not in used_topics]
    random.Random(seed).shuffle(pool)
    if prefer_format:
        pool.sort(key=lambda i: i.get("format") != prefer_format)  # stable: matches first, shuffle order kept
    return pool[:n]
