#!/usr/bin/env python3
"""Search the document library's full texts and show passages with page numbers.

Usage
  python3 search_library.py LIBRARY_DIR "term one" term2 "a phrase" [--top 10] [--snippets 3]
  python3 search_library.py LIBRARY_DIR --show D004 --pages 3-5
  python3 search_library.py LIBRARY_DIR --list

Matching ignores case and accents. A term ending in * is a prefix match
(reconcil* matches reconciliation, reconciling). Quoted multi-word terms are
matched as phrases. Documents are ranked by how many distinct terms they hit,
then by a frequency score that favours rarer terms.
"""
import argparse
import math
import re
import sys
import unicodedata
from pathlib import Path

PAGE_RE = re.compile(r"^=== page (\d+) ===$", re.M)


def fold(text):
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.casefold()


def load_docs(lib):
    docs = {}
    for path in sorted((lib / "texts").glob("*.md")):
        raw = path.read_text(encoding="utf-8", errors="replace")
        header, body = {}, raw
        if raw.startswith("---\n"):
            end = raw.find("\n---\n", 4)
            if end != -1:
                for line in raw[4:end].splitlines():
                    if ":" in line:
                        k, v = line.split(":", 1)
                        header[k.strip()] = v.strip().strip('"')
                body = raw[end + 5:]
        pages = []
        marks = list(PAGE_RE.finditer(body))
        if not marks:
            pages.append((1, body))
        for i, m in enumerate(marks):
            start = m.end()
            stop = marks[i + 1].start() if i + 1 < len(marks) else len(body)
            pages.append((int(m.group(1)), body[start:stop].strip()))
        docs[path.stem] = {"header": header, "pages": pages}
    return docs


def term_regex(term):
    term = fold(term.strip())
    prefix = term.endswith("*")
    term = term.rstrip("*")
    words = [re.escape(w) for w in term.split()]
    pat = r"\s+".join(words)
    return re.compile(r"\b" + pat + (r"\w*" if prefix else r"\b"))


def cite(doc_id, header):
    who = header.get("authors", "") or "Unknown"
    year = header.get("year", "") or "n.d."
    title = header.get("title", doc_id)
    return f"{doc_id} | {who} ({year}) {title}"


def snippet(text, m, width=220):
    a = max(0, m.start() - width)
    b = min(len(text), m.end() + width)
    s = text[a:b].replace("\n", " ")
    s = re.sub(r"\s+", " ", s)
    return ("..." if a else "") + s + ("..." if b < len(text) else "")


def search(docs, terms, top, n_snip):
    regs = [(t, term_regex(t)) for t in terms]
    folded = {}
    for d, v in docs.items():
        folded[d] = []
        for p, t in v["pages"]:
            ft = fold(t)
            # show original wording when folding kept character offsets aligned
            folded[d].append((p, ft, t if len(ft) == len(t) else ft))
    n = max(1, len(docs))
    df = {t: sum(1 for d in folded if any(r.search(ft) for _, ft, _ in folded[d])) for t, r in regs}
    results = []
    for d, pages in folded.items():
        hits, score, snips = {}, 0.0, []
        for t, r in regs:
            count = 0
            for p, ft, orig in pages:
                ms = list(r.finditer(ft))
                count += len(ms)
                for m in ms[:2]:
                    snips.append((p, t, snippet(orig, m)))
            if count:
                hits[t] = count
                score += math.log1p(count) * math.log(1 + n / df[t])
        if hits:
            # prefer pages where several terms co-occur
            page_terms = {}
            for p, t, _ in snips:
                page_terms.setdefault(p, set()).add(t)
            snips.sort(key=lambda s: (-len(page_terms[s[0]]), s[0]))
            seen, chosen = set(), []
            for s in snips:
                if s[0] in seen:
                    continue
                seen.add(s[0])
                chosen.append(s)
                if len(chosen) >= n_snip:
                    break
            results.append((len(hits), score, d, hits, chosen))
    results.sort(key=lambda r: (-r[0], -r[1]))
    print(f"Searched {len(docs)} full texts for: {', '.join(terms)}")
    if not results:
        print("No matches. Try synonyms, prefix terms (word*), or translations.")
        return
    for k, score, d, hits, chosen in results[:top]:
        print(f"\n## {cite(d, docs[d]['header'])}")
        print(f"   terms matched {k}/{len(terms)}: " + ", ".join(f"{t} x{c}" for t, c in hits.items()))
        for p, t, s in chosen:
            print(f"   [PDF p. {p}] {s}")
    if len(results) > top:
        rest = ", ".join(r[2] for r in results[top:])
        print(f"\n(+{len(results) - top} more with weaker matches: {rest})")


def show(docs, doc_id, pages_arg):
    if doc_id not in docs:
        sys.exit(f"No full text for {doc_id}. It may be catalog-only; see INDEX.md.")
    doc = docs[doc_id]
    want = None
    if pages_arg:
        want = set()
        for part in pages_arg.split(","):
            if "-" in part:
                a, b = part.split("-")
                want.update(range(int(a), int(b) + 1))
            else:
                want.add(int(part))
    print(cite(doc_id, doc["header"]))
    for p, t in doc["pages"]:
        if want is None or p in want:
            print(f"\n=== PDF p. {p} ===\n{t}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("library")
    ap.add_argument("terms", nargs="*")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--snippets", type=int, default=3)
    ap.add_argument("--show")
    ap.add_argument("--pages")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    lib = Path(a.library)
    if not (lib / "texts").is_dir():
        sys.exit(f"{lib} has no texts/ folder. Run get_library.py first and pass the path it prints.")
    docs = load_docs(lib)
    if a.list:
        for d, v in docs.items():
            print(f"{cite(d, v['header'])} [{len(v['pages'])} pages]")
    elif a.show:
        show(docs, a.show, a.pages)
    elif a.terms:
        search(docs, a.terms, a.top, a.snippets)
    else:
        ap.error("give search terms, --show ID, or --list")


if __name__ == "__main__":
    main()
