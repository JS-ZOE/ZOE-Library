#!/usr/bin/env python3
"""Append new catalogue entries to the library's single summaries file.

Usage
  python3 merge_summaries.py LIBRARY_DIR NEW_ENTRIES.yaml OUTPUT.yaml [--base EARLIER_OUTPUT.yaml]

Starts from the summaries file(s) published with the library (LIBRARY_DIR/summaries/), or
from --base when continuing in the same chat before the previous file was uploaded.
Older separate batch files are folded in too. Existing entries are kept exactly as they are
(comments and wording included); new entries are appended at the end. An entry for a
document that already has one replaces the old entry and is reported. The result is checked
to parse before it is written.
"""
import argparse
import re
import sys
from pathlib import Path

import yaml

KEY = re.compile(r"^(?![#\s])([^:\n]+?):\s*$", re.M)   # top-level 'file-name.md:' lines


def blocks(text):
    """Split YAML text into (key, block) pairs; a leading comment/header comes back with key None."""
    out, marks = [], list(KEY.finditer(text))
    if not marks:
        return [(None, text)] if text.strip() else []
    if text[:marks[0].start()].strip():
        out.append((None, text[:marks[0].start()]))
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        out.append((m.group(1).strip().strip("'\""), text[m.start():end].rstrip() + "\n"))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("library")
    ap.add_argument("new")
    ap.add_argument("output")
    ap.add_argument("--base")
    a = ap.parse_args()

    sources = []
    if a.base:
        sources.append(Path(a.base))
    else:
        folder = Path(a.library) / "summaries"
        files = sorted(folder.glob("summaries*.yaml")) if folder.is_dir() else []
        # the combined file first, then any older separate batch files
        files.sort(key=lambda p: (p.name != "summaries-all.yaml", p.name))
        sources += [f for f in files if f.name != "summaries.yaml"]   # summaries.yaml belongs to the API drafts

    header = "# Catalogue entries written by Claude from the documents' text. Edit freely;\n" \
             "# entries in catalog.yaml take precedence. New batches are appended at the end.\n"
    entries, order, folded = {}, [], []
    for src in sources:
        for key, block in blocks(src.read_text(encoding="utf-8")):
            if key is None:
                continue
            if key not in entries:
                order.append(key)
            entries[key] = block
        folded.append(src.name)

    new_text = Path(a.new).read_text(encoding="utf-8")
    yaml.safe_load(new_text)    # fail early if the new entries don't parse
    replaced, added = [], []
    for key, block in blocks(new_text):
        if key is None:
            continue
        if key in entries:
            replaced.append(key)
        else:
            order.append(key)
            added.append(key)
        entries[key] = block

    out = header + "\n" + "\n".join(entries[k] for k in order)
    data = yaml.safe_load(out)
    if not isinstance(data, dict) or len(data) != len(order):
        sys.exit("The merged file did not come out as expected; nothing written.")
    Path(a.output).write_text(out, encoding="utf-8")
    print(f"Wrote {a.output}: {len(order)} entries ({len(added)} new, {len(replaced)} replaced).")
    if replaced:
        print("Replaced entries: " + ", ".join(replaced))
    others = [n for n in folded if n not in ("summaries-all.yaml", Path(a.base).name if a.base else "")]
    if others:
        print("Folded in older batch files, which can be deleted from the repository after uploading: "
              + ", ".join(others))


if __name__ == "__main__":
    main()
