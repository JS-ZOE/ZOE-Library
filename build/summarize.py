#!/usr/bin/env python3
"""Draft catalog metadata (title, authors, year, keywords, summary) for documents that have none.

Optional. Runs only when the ANTHROPIC_API_KEY environment variable is set (in GitHub:
a repository secret). Results go to summaries.yaml, which you can edit; anything you
write in catalog.yaml always takes precedence over it.

Run from the repository root:   python build/summarize.py
"""
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

import requests
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_library import DOCS, SUPPORTED, extract  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "summaries.yaml"
MAX_PER_RUN = 25
MAX_CHARS = 15000

PROMPT = """You are cataloguing a document for a research library. From the text below, return only a JSON object with these keys:
"title" (string), "authors" (list of "Surname, Firstname"; empty list if none are named), "year" (number or null),
"type" (e.g. journal article, report, policy brief, book chapter, web page), "language" (ISO code),
"keywords" (5 to 10 short terms, including key named places, institutions and concepts),
"summary" (3 to 5 sentences in English: the main argument or purpose, the material or method, the key findings, and what is distinctive).
Base everything on the text; do not guess authors or years that are not stated.

Source address (if known): {link}

TEXT:
{text}"""


def main():
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        print("ANTHROPIC_API_KEY not set; skipping automatic summaries.")
        return
    config = yaml.safe_load((ROOT / "library.yaml").read_text(encoding="utf-8")) or {}
    model = config.get("summary_model") or "claude-haiku-5-5"
    catalog = (yaml.safe_load((ROOT / "catalog.yaml").read_text(encoding="utf-8")) or {}).get("documents") or [] \
        if (ROOT / "catalog.yaml").exists() else []
    described = {d.get("file") for d in catalog if d and d.get("summary")}
    done = yaml.safe_load(OUT.read_text(encoding="utf-8")) or {} if OUT.exists() else {}
    covered = set(done)
    for f in ROOT.glob("summaries-*.yaml"):          # batch files written in chat
        covered |= set((yaml.safe_load(f.read_text(encoding="utf-8")) or {}).keys())
    state = json.loads((ROOT / "sources-state.json").read_text(encoding="utf-8")) \
        if (ROOT / "sources-state.json").exists() else {}
    links = {v.get("file"): u for u, v in state.items() if v.get("file")}

    todo = [p for p in sorted(DOCS.rglob("*")) if p.is_file() and p.suffix.lower() in SUPPORTED
            and p.name not in described and p.name not in covered]
    print(f"{len(todo)} documents need a summary; drafting up to {MAX_PER_RUN} with {model}.")
    for path in todo[:MAX_PER_RUN]:
        text = "\n".join(extract(path))[:MAX_CHARS]
        if len(text) < 300:
            print(f"  skip {path.name}: too little text")
            continue
        try:
            r = requests.post(
                os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/") + "/v1/messages",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                json={"model": model, "max_tokens": 900,
                      "messages": [{"role": "user", "content": PROMPT.format(link=links.get(path.name, "unknown"), text=text)}]},
                timeout=120)
            r.raise_for_status()
            reply = "".join(b.get("text", "") for b in r.json().get("content", []))
            data = json.loads(re.search(r"\{.*\}", reply, re.S).group(0))
        except Exception as e:
            print(f"  WARNING {path.name}: {e}")
            continue
        entry = {k: data.get(k) for k in ("title", "authors", "year", "type", "language", "keywords", "summary") if data.get(k)}
        entry["generated"] = f"{dt.date.today().isoformat()} by {model} (edit freely)"
        done[path.name] = entry
        print(f"  + {path.name}: {entry.get('title', '')[:70]}")
        OUT.write_text("# Drafted automatically. Edit freely; catalog.yaml takes precedence.\n"
                       + yaml.safe_dump(done, allow_unicode=True, sort_keys=True, width=100), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
