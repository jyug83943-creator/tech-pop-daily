"""Bounded daily generation retries. Never retry uncertain/partial uploads."""
import subprocess
import sys
import os
import uuid

from .common import load_config, load_history, log, save_history


def run(attempts=2):
    attempts = max(1, min(3, int(attempts)))
    env = dict(os.environ, TECHPOP_GENERATION_RUN=uuid.uuid4().hex)
    for attempt in range(attempts):
        result = subprocess.run([sys.executable, "-m", "src.main"], env=env)
        if result.returncode != 2:
            return result.returncode
        if attempt + 1 < attempts:
            log("Quality review blocked this topic before upload; trying another topic for this slot.")
    return 2


def main():
    cfg = load_config()
    if os.environ.get("UPLOAD", "true").lower() != "false":
        from . import cadence, learn
        history = load_history()
        if learn.refresh_stats(history):
            save_history(history)  # fresh views decide the winner hold
        if not cadence.gate(history, cfg, log):
            log("No Short this slot: the last one still has the channel to itself.")
            return 0
    return run(cfg.get("fallback", {}).get("daily_quality_attempts", 2))


if __name__ == "__main__":
    raise SystemExit(main())
