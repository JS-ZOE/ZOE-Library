#!/usr/bin/env python3
"""Find the most current copy of the document library and print where it is.

Tries, in order:
  1. a live copy fetched in the last hour (reused, so repeat checks are fast)
  2. a fresh fetch of only the library/ folder from the GitHub repository
  3. the snapshot bundled inside this skill

Prints a short report; the line starting LIBRARY_DIR= is the path to use.
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
CONFIG = json.loads((SKILL_DIR / "library.json").read_text(encoding="utf-8"))
CACHE = Path("/tmp") / f"{CONFIG['skill_name']}-live"
FRESH_SECONDS = 3600


def run(cmd, cwd=None, timeout=90):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)


def info(lib):
    try:
        return json.loads((lib / "BUILD_INFO.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def fetch_live():
    repo, branch = CONFIG.get("repo"), CONFIG.get("branch", "main")
    if not repo or not shutil.which("git"):
        return None, "no repository configured" if not repo else "git not available"
    tmp = CACHE.with_name(CACHE.name + "-tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        # sparse, blob-less clone: downloads only library/, never the PDFs
        r = run(["git", "clone", "--depth", "1", "--branch", branch, "--filter=blob:none",
                 "--sparse", repo, str(tmp)])
        if r.returncode == 0:
            r = run(["git", "sparse-checkout", "set", "library"], cwd=tmp)
        if r.returncode != 0:
            err = r.stderr.strip()
            if "Username" in err or "not found" in err.lower():
                return None, "repository not reachable (it may be private, renamed or deleted)"
            if "403" in err or "proxy" in err.lower() or "resolve host" in err.lower():
                return None, "GitHub is blocked by this account's network settings for code execution"
            return None, (err.splitlines() or ["git failed"])[-1]
    except subprocess.TimeoutExpired:
        return None, "timed out reaching GitHub"
    if not (tmp / "library" / "INDEX.md").exists():
        return None, "repository has no built library yet"
    shutil.rmtree(CACHE, ignore_errors=True)
    tmp.rename(CACHE)
    (CACHE / ".fetched").write_text(str(time.time()))
    return CACHE / "library", None


def main():
    refresh = "--refresh" in sys.argv
    bundled = SKILL_DIR / "library"
    lib, source, note = None, None, None

    stamp = CACHE / ".fetched"
    if not refresh and stamp.exists() and time.time() - float(stamp.read_text()) < FRESH_SECONDS:
        lib, source = CACHE / "library", "live (fetched within the last hour)"
    else:
        lib, err = fetch_live()
        if lib:
            source = "live (just fetched from GitHub)"
        else:
            note = err
            lib, source = bundled, "bundled snapshot"

    meta = info(lib)
    print(f"LIBRARY_DIR={lib}")
    print(f"SOURCE={source}")
    print(f"BUILT={meta.get('built', 'unknown')}")
    print(f"DOCUMENTS={meta.get('documents', '?')} (full texts: {meta.get('full_texts', '?')})")
    if note:
        print(f"LIVE_FETCH_FAILED={note}")
        print("NOTE=Using the snapshot bundled with the skill; documents added since "
              f"{meta.get('built', 'the build date')} are not included.")


if __name__ == "__main__":
    main()
