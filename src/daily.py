"""Bounded daily generation retries. Never retry uncertain/partial uploads."""
import subprocess
import sys
import os
import uuid

from .common import load_config, log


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


if __name__ == "__main__":
    raise SystemExit(run(load_config().get("fallback", {}).get("daily_quality_attempts", 2)))
