#!/usr/bin/env python3
"""Print the next batch of documents whose catalogue entry is missing or weak, with their text.

Usage
  python3 catalog_batch.py LIBRARY_DIR [--size 12] [--start 0] [--chars 5000]

Documents come from LIBRARY_DIR/CATALOG_GAPS.json, most urgent first. For each one it
prints what is already known, what is missing, and the opening and closing text of the
document (where summaries and conclusions usually are). Use --start to continue with
later documents in the same chat before the earlier batch has been uploaded.
"""
import argparse
import json
import re
import sys
from pathlib import Path


def pages_of(text):
    marks = list(re.finditer(r"^=== page (\d+) ===$", text, re.M))
    if not marks:
        return [(1, text)]
    return [(int(m.group(1)), text[m.end():(marks[i + 1].start() if i + 1 < len(marks) else len(text))].strip())
            for i, m in enumerate(marks)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("library")
    ap.add_argument("--size", type=int, default=12)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--chars", type=int, default=5000, help="characters of opening text per document")
    a = ap.parse_args()
    lib = Path(a.library)
    gaps_file = lib / "CATALOG_GAPS.json"
    if not gaps_file.exists():
        sys.exit("No CATALOG_GAPS.json in this library build. The repository needs the current build scripts.")
    data = json.loads(gaps_file.read_text(encoding="utf-8"))
    docs = data["documents"]
    batch = docs[a.start:a.start + a.size]
    print(f"Catalogue gaps: {len(docs)} documents (list built {data.get('built')}). "
          f"This batch: {a.start + 1}-{a.start + len(batch)}.")
    if not batch:
        print("Nothing left in this range.")
        return
    for n, d in enumerate(batch, a.start + 1):
        print("\n" + "=" * 100)
        print(f"[{n}] FILE KEY: {d['file']}    (id {d['id']})")
        print(f"Known: title={d.get('title')!r} | authors={d.get('authors') or '-'} | year={d.get('year') or '-'} "
              f"| type={d.get('type') or '-'} | language={d.get('language') or '-'}")
        if d.get("link"):
            print(f"Source: {d['link']}" + (f"  (listed on {d['listed_on']})" if d.get("listed_on") else ""))
        print("Missing: " + "; ".join(d["missing"]))
        path = lib / "texts" / f"{d['id']}.md"
        if not path.exists():
            print("(no full text available: describe it from its source page, or say you could not)")
            continue
        raw = path.read_text(encoding="utf-8", errors="replace")
        raw = raw.split("\n---\n", 1)[1] if raw.startswith("---\n") else raw
        pages = pages_of(raw)
        opening, used = [], 0
        for p, t in pages:
            if used >= a.chars:
                break
            chunk = t[:a.chars - used]
            opening.append(f"--- PDF p. {p} ---\n{chunk}")
            used += len(chunk)
        print(f"Pages: {len(pages)}\n--- OPENING ---\n" + "\n".join(opening))
        if len(pages) > 3:
            tail_p, tail_t = pages[-1] if len(pages[-1][1]) > 400 else pages[-2]
            print(f"--- CLOSING (PDF p. {tail_p}) ---\n{tail_t[-1500:]}")
    nxt = a.start + len(batch)
    if nxt < len(docs):
        print(f"\nNext batch in this chat: --start {nxt}")


if __name__ == "__main__":
    main()
