#!/usr/bin/env python3
"""Fetch the current document library from its GitHub repository and print where it is.

The skill carries no copy of the library: answers are based on the latest version in the
repository or on nothing. A copy fetched earlier in this session is reused only while it is
still the latest version (checked against the repository each time).

Prints a short report. On success the line starting LIBRARY_DIR= is the path to use.
If the repository can't be reached it prints LIBRARY_UNAVAILABLE=<reason> and exits with code 2.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
CONFIG = json.loads((SKILL_DIR / "library.json").read_text(encoding="utf-8"))
CACHE = Path("/tmp") / f"{CONFIG['skill_name']}-live"


def run(cmd, cwd=None, timeout=90):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)


def info(lib):
    try:
        return json.loads((lib / "BUILD_INFO.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def explain(err):
    if "Username" in err or "not found" in err.lower():
        return "the repository was not found (it may be private, renamed or deleted)"
    if "403" in err or "proxy" in err.lower() or "resolve host" in err.lower() or "connect" in err.lower():
        return "GitHub is blocked by this account's network settings for code execution"
    return (err.strip().splitlines() or ["git failed"])[-1]


def latest_commit(repo, branch):
    """The repository's current commit, or raises RuntimeError with a readable reason."""
    try:
        r = run(["git", "ls-remote", repo, f"refs/heads/{branch}"], timeout=30)
    except subprocess.TimeoutExpired:
        raise RuntimeError("timed out reaching GitHub")
    if r.returncode != 0 or not r.stdout.strip():
        raise RuntimeError(explain(r.stderr or "branch not found"))
    return r.stdout.split()[0]


def fetch(repo, branch, commit):
    tmp = CACHE.with_name(CACHE.name + "-tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        # sparse, blob-less clone: downloads only library/, never the original documents
        r = run(["git", "clone", "--depth", "1", "--branch", branch, "--filter=blob:none",
                 "--sparse", repo, str(tmp)])
        if r.returncode == 0:
            r = run(["git", "sparse-checkout", "set", "library"], cwd=tmp)
    except subprocess.TimeoutExpired:
        raise RuntimeError("timed out downloading the library from GitHub")
    if r.returncode != 0:
        raise RuntimeError(explain(r.stderr))
    if not (tmp / "library" / "INDEX.md").exists():
        raise RuntimeError("the repository has no built library yet")
    shutil.rmtree(CACHE, ignore_errors=True)
    tmp.rename(CACHE)
    (CACHE / ".commit").write_text(commit)


def main():
    repo, branch = CONFIG.get("repo"), CONFIG.get("branch", "main")
    try:
        if not repo:
            raise RuntimeError("no repository is configured for this skill")
        if not shutil.which("git"):
            raise RuntimeError("git is not available in this environment")
        commit = latest_commit(repo, branch)
        stamp = CACHE / ".commit"
        if stamp.exists() and stamp.read_text().strip() == commit and (CACHE / "library" / "INDEX.md").exists():
            source = "live (already fetched in this session; still the latest version)"
        else:
            fetch(repo, branch, commit)
            source = "live (just fetched from GitHub)"
    except RuntimeError as e:
        print(f"LIBRARY_UNAVAILABLE={e}")
        print(f"REPOSITORY={repo}")
        print("NOTE=The library could not be fetched, so no answer from it can be given. "
              "Do not answer from the library's contents from memory.")
        sys.exit(2)

    lib = CACHE / "library"
    meta = info(lib)
    print(f"LIBRARY_DIR={lib}")
    print(f"SOURCE={source}")
    print(f"BUILT={meta.get('built', 'unknown')}")
    print(f"DOCUMENTS={meta.get('documents', '?')} (full texts: {meta.get('full_texts', '?')})")


if __name__ == "__main__":
    main()
