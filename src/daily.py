"""Bounded daily generation retries. Never retry uncertain/partial uploads."""
import subprocess
import sys

from .common import load_config, log


def run(attempts=2):
    attempts = max(1, min(3, int(attempts)))
    for attempt in range(attempts):
        result = subprocess.run([sys.executable, "-m", "src.main"])
        if result.returncode != 2:
            return result.returncode
        if attempt + 1 < attempts:
            log("Quality review blocked this topic before upload; trying another topic for this slot.")
    return 2


if __name__ == "__main__":
    raise SystemExit(run(load_config().get("fallback", {}).get("daily_quality_attempts", 2)))
