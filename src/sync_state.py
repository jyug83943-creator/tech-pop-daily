"""Push bot state, resolving concurrent JSON updates with a three-way merge.

Unknown or conflicting scalar changes fail closed; publication receipts are
never discarded to make a push succeed.
"""
import json
import os
import subprocess
import time
from pathlib import Path


def merge(base, remote, local, trail=()):
    if remote == local or local == base:
        return remote
    if remote == base:
        return local
    if all(isinstance(v, dict) for v in (base, remote, local)):
        result = {}
        for key in remote.keys() | local.keys():
            if key not in remote:
                if key not in base:
                    result[key] = local[key]
                elif local[key] != base[key]:
                    raise ValueError(f"Concurrent deletion: {key}")
            elif key not in local:
                if key not in base:
                    result[key] = remote[key]
                elif remote[key] != base[key]:
                    raise ValueError(f"Concurrent deletion: {key}")
            else:
                result[key] = merge(base.get(key), remote[key], local[key], trail + (key,))
        return result
    if all(isinstance(v, list) for v in (base, remote, local)):
        identity = next((key for key in ("file", "video_id", "id")
                         if all(isinstance(v, dict) and v.get(key) for v in base + remote + local)), None)
        if identity:
            before = {v[identity]: v for v in base}
            theirs = {v[identity]: v for v in remote}
            ours = {v[identity]: v for v in local}
            merged = merge(before, theirs, ours, trail)
            order = list(dict.fromkeys([v[identity] for v in remote + local]))
            return [merged[k] for k in order if k in merged]
        if trail == ("recent_styles",):
            result = list(remote)
            for value in local:
                if value not in result:
                    result.append(value)
            return result[-12:]
        # Rotation lists are append-only histories with bounded retention.
        if all(not isinstance(v, (list, dict)) for v in remote + local):
            return list(dict.fromkeys(remote + local))
    # Two new dictionaries can contain independent fields of the same receipt.
    if base is None and isinstance(remote, dict) and isinstance(local, dict):
        return merge({}, remote, local, trail)
    raise ValueError("Concurrent state changes need manual resolution")


def git(*args, check=True):
    return subprocess.run(["git", *args], check=check, capture_output=True, text=True,
                          encoding="utf-8", env=dict(os.environ, GIT_EDITOR="true"))


def resolve_json_conflicts():
    paths = git("diff", "--name-only", "--diff-filter=U").stdout.splitlines()
    if not paths:
        return False
    resolved = {}
    for name in paths:
        path = Path(name)
        if path.suffix != ".json" or not name.startswith("data/") or ".." in path.parts:
            raise ValueError(f"Refusing to auto-resolve {name}")
        stages = [git("show", f":{stage}:{name}", check=False) for stage in (1, 2, 3)]
        values = [json.loads(s.stdout) if s.returncode == 0 else {} for s in stages]
        resolved[name] = merge(*values)
    # Validate every conflict before writing any resolution.
    for name, value in resolved.items():
        Path(name).write_text(json.dumps(value, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        git("add", "--", name)
    return True


def sync():
    for attempt in range(5):
        git("fetch", "-q", "origin", "main")
        result = git("rebase", "origin/main", check=False)
        try:
            while result.returncode and resolve_json_conflicts():
                result = git("rebase", "--continue", check=False)
            if result.returncode:
                raise RuntimeError(result.stderr)
        except Exception:
            git("rebase", "--abort", check=False)
            raise
        pushed = git("push", "origin", "HEAD:main", check=False)
        if pushed.returncode == 0:
            return
        if attempt < 4:
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("State push failed after five attempts; local receipts remain committed")


if __name__ == "__main__":
    sync()
