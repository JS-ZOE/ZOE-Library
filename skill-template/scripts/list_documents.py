#!/usr/bin/env python3
"""List and filter the library's documents by date added, publication year, type, language or keyword.

Usage
  python3 list_documents.py LIBRARY_DIR [--added-since 2026-11-01] [--year-from 2023] [--year-to 2025]
                            [--type "policy brief"] [--language de] [--keyword "fiscal"]
                            [--sort added|year|title] [--brief] [--json]

Each document is printed with its ID, citation, type, language, date added, link and a
short description (summary or excerpt). --keyword matches title, keywords and description
(case- and accent-insensitive; several --keyword options must all match). --brief prints
one line per document.
"""
import argparse
import json
import sys
import unicodedata
from pathlib import Path


def fold(t):
    t = unicodedata.normalize("NFKD", str(t or ""))
    return "".join(c for c in t if not unicodedata.combining(c)).casefold()


def year_of(d):
    try:
        return int(str(d.get("year"))[:4])
    except (TypeError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("library")
    ap.add_argument("--added-since")
    ap.add_argument("--year-from", type=int)
    ap.add_argument("--year-to", type=int)
    ap.add_argument("--type")
    ap.add_argument("--language")
    ap.add_argument("--keyword", action="append", default=[])
    ap.add_argument("--sort", choices=["added", "year", "title"], default="added")
    ap.add_argument("--brief", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    path = Path(a.library) / "catalog.json"
    if not path.exists():
        sys.exit("No catalog.json in this library build. The repository needs the current build scripts.")
    data = json.loads(path.read_text(encoding="utf-8"))
    docs = data["documents"]

    def keep(d):
        if a.added_since and (d.get("added") or "") < a.added_since:
            return False
        y = year_of(d)
        if a.year_from and (y is None or y < a.year_from):
            return False
        if a.year_to and (y is None or y > a.year_to):
            return False
        if a.type and fold(a.type) not in fold(d.get("type")):
            return False
        if a.language and fold(a.language) != fold(d.get("language")):
            return False
        hay = fold(" ".join([d.get("title") or "", " ".join(d.get("keywords") or []), d.get("description") or ""]))
        return all(fold(k) in hay for k in a.keyword)

    hits = [d for d in docs if keep(d)]
    if a.sort == "added":
        hits.sort(key=lambda d: (d.get("added") or "", year_of(d) or 0), reverse=True)
    elif a.sort == "year":
        hits.sort(key=lambda d: (year_of(d) or 0, d.get("title") or ""))
    else:
        hits.sort(key=lambda d: fold(d.get("title")))

    if a.json:
        print(json.dumps(hits, indent=1, ensure_ascii=False))
        return
    print(f"{len(hits)} of {len(docs)} documents (catalogue built {data.get('built')}).")
    for d in hits:
        who = "; ".join(d.get("authors") or []) or "Unknown"
        cite = f"{who} ({d.get('year') or 'n.d.'}). {d.get('title')}"
        if a.brief:
            print(f"- {d['id']} | {cite} | added {d.get('added')}")
            continue
        meta = " | ".join(x for x in [d.get("type"), d.get("language"), f"added {d.get('added')}",
                                       "full text" if d.get("full_text") else "catalogue only"] if x)
        print(f"\n## {d['id']}\n{cite}\n{meta}")
        if d.get("link"):
            print(f"Link: {d['link']}")
        if d.get("description"):
            print(f"{d.get('description_kind') or 'Description'}: {d['description']}")


if __name__ == "__main__":
    main()
