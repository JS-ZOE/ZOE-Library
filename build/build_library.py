#!/usr/bin/env python3
"""Build the searchable library and the Claude skill from documents/ and catalog.yaml.

Run from the repository root:   python build/build_library.py

Produces
  library/INDEX.md          one entry per document: citation, summary, keywords
  library/texts/<ID>.md     extracted full text with page markers
  library/BUILD_INFO.json   build date and counts
  dist/<skill_name>/        the skill folder
  dist/<skill_name>.skill   the skill packaged for upload to Claude
"""
import datetime as dt
import json
import os
import re
import shutil
import sys
import unicodedata
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "documents"
LIB = ROOT / "library"
DIST = ROOT / "dist"
TEMPLATE = ROOT / "skill-template"
SUPPORTED = {".pdf", ".docx", ".md", ".txt"}
warnings = []


# ---------- helpers ----------

def slug(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "doc"


def clean(text):
    text = text.replace("\x00", "")
    text = re.sub(r"-\n(?=[a-zäöüéèàß])", "", text)  # re-join hyphenated line breaks
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


OCR_LANGS = "eng+deu"     # set from library.yaml: ocr_languages
OCR_MAX_PAGES = 150


def low_text(pages):
    return sum(len(p) for p in pages) < 100 * max(1, len(pages))


def ocr_pdf(data):
    """Recognise text in a scanned PDF (bytes). Returns page texts, or None if OCR isn't available."""
    import shutil, subprocess, tempfile
    if not (shutil.which("tesseract") and shutil.which("pdftoppm")):
        return None
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "in.pdf"
        src.write_bytes(data)
        try:
            subprocess.run(["pdftoppm", "-r", "200", "-gray", "-png", "-l", str(OCR_MAX_PAGES), str(src),
                            str(Path(d) / "p")], check=True, capture_output=True, timeout=900)
        except Exception:
            return None
        pages = []
        for img in sorted(Path(d).glob("p-*.png"), key=lambda p: int(p.stem.rsplit("-", 1)[-1])):
            try:
                r = subprocess.run(["tesseract", str(img), "-", "-l", OCR_LANGS],
                                   capture_output=True, text=True, timeout=300)
                pages.append(clean(r.stdout))
            except Exception:
                pages.append("")
        return pages


def pdf_pages(data):
    """Page texts of a PDF (bytes), using OCR when the PDF has (almost) no text layer."""
    import io
    from pypdf import PdfReader
    pages = []
    for page in PdfReader(io.BytesIO(data)).pages:
        try:
            pages.append(clean(page.extract_text() or ""))
        except Exception:
            pages.append("")
    if low_text(pages):
        ocr = ocr_pdf(data)
        if ocr and sum(len(p) for p in ocr) > sum(len(p) for p in pages):
            return ocr
    return pages


def extract(path):
    """Return a list of page texts."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        return pdf_pages(path.read_bytes())
    if ext == ".docx":
        import docx
        d = docx.Document(str(path))
        parts = [p.text for p in d.paragraphs]
        for table in d.tables:
            for row in table.rows:
                parts.append(" | ".join(c.text for c in row.cells))
        return [clean("\n".join(parts))]
    text = path.read_text(encoding="utf-8", errors="replace")
    marks = list(re.finditer(r"^=== page (\d+) ===$", text, re.M))
    if marks:   # text saved page by page (PDFs collected from a website)
        pages = [text[m.end():(marks[i + 1].start() if i + 1 < len(marks) else len(text))].strip()
                 for i, m in enumerate(marks)]
        return [clean(p) for p in pages]
    return [clean(text)]


# ---------- automatic excerpts and citation details (no API needed) ----------

SUMMARY_HEADINGS = (r"executive summary|summary|abstract|key messages|key findings|key takeaways|in brief|"
                    r"zusammenfassung|kurzfassung|das wichtigste in k(?:ü|ue)rze|kernaussagen|auf einen blick|"
                    r"management summary|introduction|einleitung")
HEADING_RE = re.compile(r"(?:^|\n)\s*(?:\d+\.?\s*)?(" + SUMMARY_HEADINGS + r")\s*:?\s*(?:\n|(?=[A-ZÄÖÜ]))", re.I)
MONTHS = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|januar|februar|märz|mai|juni|juli|okt|dez)[a-zä]*\.?"


def sentence_cut(text, n=700):
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= n:
        return text
    cut = text[:n]
    end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    return (cut[:end + 1] if end > n * 0.5 else cut.rsplit(" ", 1)[0] + " ...").strip()


def proseish(chunk):
    words = re.findall(r"[A-Za-zÄÖÜäöüß]+", chunk)
    if len(words) < 40:
        return False
    lower = sum(1 for w in words if w[0].islower())
    return lower / len(words) > 0.55 and chunk.count(".") >= 2 and "....." not in chunk


def auto_excerpt(pages, is_web):
    """(label, excerpt) from the document's own summary section, or its first real paragraph."""
    text = "\n".join(pages)
    if is_web:   # drop our '# title' and 'Source:' lines and the repeated title/date at the top
        text = re.sub(r"\A#[^\n]*\n+Source:[^\n]*\n+", "", text)
        flat = re.sub(r"\s+", " ", text).strip()
        d = re.search(r"\b\d{1,2}\.\d{1,2}\.(?:19|20)\d\d\b", flat[:400])
        if d:
            before, after = flat[:d.start()].strip(), flat[d.end():].strip()
            if before and after.startswith(before):
                after = after[len(before):].strip()
            text = after
    head = "\n".join(pages[:15]) if not is_web else text
    for m in HEADING_RE.finditer(head):
        follow = head[m.end():m.end() + 1500]
        if re.search(r"\.{4,}|…{2,}", follow[:300]) or len(re.findall(r"\s\d{1,3}\s*\n", follow[:400])) >= 3:
            continue     # a table of contents, not the section itself
        if proseish(follow[:900]):
            kind = m.group(1).lower()
            label = "introduction" if kind in ("introduction", "einleitung") else "summary"
            return label, sentence_cut(follow)
    # no summary heading: first stretch that reads like running prose
    flat = re.sub(r"\s+", " ", text)
    for start in range(0, min(len(flat), 20000), 300):
        if proseish(flat[start:start + 900]):
            dot = flat.find(". ", start)
            begin = dot + 2 if 0 <= dot - start < 250 and start else start
            return "text", sentence_cut(flat[begin:])
    return None, None


def auto_citation(pages, is_web):
    """Authors and year from 'Please cite as ...' lines, publication dates, or a web page's date."""
    first = re.sub(r"\s+", " ", " ".join(pages[:4]))[:12000]
    out = {}
    m = re.search(r"(?:please cite (?:this (?:paper|report|publication|study) )?as|suggested citation|"
                  r"bitte zitieren (?:als|wie folgt)|zitiervorschlag)\s*:?\s*(.{3,250}?)\(((?:19|20)\d\d)\)",
                  first, re.I)
    if m:
        authors = m.group(1).strip(" ,;:")
        if 2 < len(authors) < 200 and not re.search(r"https?://", authors):
            out["authors"] = [authors]      # one string, kept as written in the document
        out["year"] = int(m.group(2))
    if "year" not in out:
        m = re.search(r"(?:published|veröffentlicht|publication date|erschienen)\s*:?\s*(?:\d{1,2}\.?\s*)?(?:"
                      + MONTHS + r"\s*)?((?:19|20)\d\d)", first, re.I)
        if not m and is_web:
            m = re.search(r"\b\d{1,2}\.\d{1,2}\.((?:19|20)\d\d)\b", first[:1500])
        if m:
            out["year"] = int(m.group(1))
    if out.get("year") and not (1990 <= out["year"] <= dt.date.today().year + 1):
        out.pop("year")
    return out


TYPE_RULES = [   # (pattern in title/file name/address, type); first match wins
    (r"press[- ]?release|pressemitteilung", "press release"),
    (r"media[- ]?brief", "media brief"),
    (r"executive[- ]?summary|zusammenfassung", "executive summary"),
    (r"policy[- _]?brief", "policy brief"),
    (r"policy[- _]?note", "policy note"),
    (r"discussion[- _]?paper|\bdp\d*\b|-dp\d*-|voeoe-dp", "discussion paper"),
    (r"working[- _]?paper", "working paper"),
    (r"fact[- _]?sheet", "factsheet"),
    (r"slide|\bppt\b|webinar", "slide deck"),
    (r"deliverable|\bd\d\.\d", "project deliverable"),
    (r"briefing", "briefing"),
    (r"toolkit|toolbox|tool\b", "toolkit"),
    (r"country[- _]?brief", "country brief"),
    (r"methodolog", "methodology note"),
    (r"proposal", "proposal"),
    (r"report|bericht|studie|study", "report"),
]


def auto_type(e, path):
    link = str(e.get("link") or "")
    if "/news/" in link or "/blog/" in link:
        return "news post"
    hay = " ".join([str(e.get("title") or ""), path.name, link]).lower()
    for pat, kind in TYPE_RULES:
        if re.search(pat, hay):
            return kind
    if e.get("_webpage"):
        return "web page"
    return None


def pdf_title(path):
    if path.suffix.lower() in (".md", ".txt"):
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines()[:20]:
            if line.startswith("# "):
                return line[2:].strip()
        return None
    if path.suffix.lower() != ".pdf":
        return None
    try:
        from pypdf import PdfReader
        t = (PdfReader(str(path)).metadata or {}).get("/Title")
        return str(t).strip() if t and len(str(t).strip()) > 3 else None
    except Exception:
        return None


LINK_WORDS = re.compile(r"download|herunterladen|read the full|full report|click here|zum bericht|pdf", re.I)


def clean_title(title):
    """Drop link text like '(Download the publication (German))' that came from a 'Download' button."""
    t = one_line(title)
    m = re.search(r"\s*\(((?:[^()]|\([^()]*\))*)\)\s*$", t)
    if m and LINK_WORDS.search(m.group(1)) and m.start() > 0:
        t = t[:m.start()].strip()
    return t


def as_list(v):
    if v is None:
        return []
    if isinstance(v, str):
        return [s.strip() for s in v.split(";" if ";" in v else ",") if s.strip()]
    return [str(x) for x in v]


def one_line(v):
    return re.sub(r"\s+", " ", str(v or "")).strip()


# ---------- build ----------

def load_yaml(name, default):
    p = ROOT / name
    if not p.exists():
        return default
    return yaml.safe_load(p.read_text(encoding="utf-8")) or default


def main():
    global OCR_LANGS
    config = load_yaml("library.yaml", {})
    OCR_LANGS = config.get("ocr_languages") or OCR_LANGS
    catalog = load_yaml("catalog.yaml", {}).get("documents") or []

    skill_name = slug(config.get("skill_name") or "document-library")
    repo = config.get("repo") or (
        f"https://github.com/{os.environ['GITHUB_REPOSITORY']}" if os.environ.get("GITHUB_REPOSITORY") else "")
    branch = config.get("branch") or os.environ.get("GITHUB_REF_NAME") or "main"

    paths = [p for p in sorted(DOCS.rglob("*")) if p.is_file() and p.suffix.lower() in SUPPORTED]
    files = {p.name: p for p in paths if "web" in p.relative_to(DOCS).parts}
    # documents uploaded by hand: one with the same name as a stored web page (a publication's summary page
    # or a partner page) is the real document behind that page, so it takes the page's place
    replaced = set()
    for p in paths:
        if "web" not in p.relative_to(DOCS).parts:
            if p.name in files and "web" in files[p.name].relative_to(DOCS).parts:
                replaced.add(p.name)
            files[p.name] = p
    entries, used_ids, matched = [], set(), set()

    def new_id(preferred):
        base = slug(preferred)
        i, cand = 2, base
        while cand in used_ids:
            cand, i = f"{base}-{i}", i + 1
        used_ids.add(cand)
        return cand

    for item in catalog:
        item = dict(item or {})
        fname = item.get("file")
        if fname:
            if fname not in files:
                warnings.append(f"catalog.yaml lists '{fname}' but it is not in documents/ (kept as catalog-only)")
                fname = None
            else:
                matched.add(fname)
        item["_path"] = files.get(fname) if fname else None
        item["id"] = new_id(item.get("id") or (Path(fname).stem if fname else item.get("title", "doc")))
        entries.append(item)

    # metadata from the website fetcher and from automatic summaries fills the gaps
    drafted = {}
    for f in sorted(ROOT.glob("summaries*.yaml")):     # summaries.yaml plus batch files written in chat
        data = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        if isinstance(data, dict):
            for k, v in data.items():
                if isinstance(v, dict):
                    drafted.setdefault(k, {}).update({kk: vv for kk, vv in v.items() if vv not in (None, "", [])})
    state_path = ROOT / "sources-state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    web = {v["file"]: dict(v, link=u) for u, v in state.items() if v.get("file")}
    for name in replaced:
        if name in web:
            web[name] = dict(web[name], kind="manual", manual=True)
    # entries written for a hand-uploaded PDF still apply after it has been turned into a .md text file
    drafted_by_stem = {Path(k).stem: v for k, v in drafted.items()}
    # documents uploaded by hand to documents/manual/ under the name MANUAL_UPLOADS_NEEDED.md gave
    for u, v in state.items():
        if v.get("manual_stem"):
            for p in files.values():
                if p.stem == v["manual_stem"] and "web" not in p.relative_to(DOCS).parts and p.name not in web:
                    web[p.name] = {"title": v.get("via_title"), "link": u, "via": v.get("via"),
                                   "first_seen": v.get("first_seen"), "manual": True}

    # a publication's summary page is only a stand-in: drop it once its real document is in
    superseded = {v["via"] for v in web.values() if v.get("via")}
    for fname, v in list(web.items()):
        if v.get("kind") == "page" and v.get("link") in superseded and fname in files:
            files.pop(fname)

    def fill(item, fname):
        own = drafted.get(fname) or (drafted_by_stem.get(Path(fname).stem) if "web" not in files[fname].relative_to(DOCS).parts else None) \
            if fname in files else drafted.get(fname)
        for source, extra in (("auto", own or {}), ("web", web.get(fname) or {})):
            for k in ("title", "authors", "year", "type", "language", "keywords", "summary", "link"):
                if extra.get(k) and not item.get(k):
                    item[k] = extra[k]
                    if k == "summary" and source == "auto":
                        item["_auto_summary"] = True
        if fname in web and not item.get("found"):
            item["found"] = web[fname].get("first_seen")
        if fname in web and web[fname].get("via") and not item.get("listed_on"):
            item["listed_on"] = web[fname]["via"]

    for item in entries:
        if item.get("file") and item["_path"]:
            fill(item, item["file"])

    for fname, path in files.items():
        if fname in matched:
            continue
        item = {"id": new_id(path.stem), "file": fname, "_path": path}
        fill(item, fname)
        item.setdefault("title", pdf_title(path) or path.stem.replace("_", " ").replace("-", " "))
        entries.append(item)

    # fresh output
    previous_added = {}
    try:
        for d in json.loads((LIB / "catalog.json").read_text(encoding="utf-8"))["documents"]:
            if d.get("added") and d.get("file"):
                previous_added[d["file"]] = d["added"]
    except Exception:
        pass
    shutil.rmtree(LIB, ignore_errors=True)
    (LIB / "texts").mkdir(parents=True)

    full_texts = 0
    for e in entries:
        e["_pages"] = 0
        path = e["_path"]
        if not path or e.get("fulltext") is False:
            continue
        pages = extract(path)
        chars = sum(len(p) for p in pages)
        e["_pages"] = len(pages)
        e["_webpage"] = path.suffix.lower() == ".md" and "web" in path.relative_to(DOCS).parts \
            and not re.search(r"^=== page \d+ ===$", path.read_text(encoding="utf-8", errors="replace"), re.M)
        if chars < 100 * max(1, len(pages)):
            e["_low_text"] = True
            warnings.append(f"'{path.name}': almost no text (a scanned PDF?). Text recognition is tried on the "
                            "next website check; if it stays empty, add a summary in catalog.yaml.")
        if chars == 0:
            continue
        e["_opening"] = one_line(" ".join(pages))[:500]
        is_web = path.suffix.lower() == ".md" and "web" in path.relative_to(DOCS).parts
        if not e.get("summary"):
            label, excerpt = auto_excerpt(pages, is_web)
            if excerpt:
                e["_excerpt"], e["_excerpt_label"] = excerpt, label
        if not e.get("type"):
            guessed = auto_type(e, path)
            if guessed:
                e["type"], e["_auto_type"] = guessed, True
        if not e.get("authors") or not e.get("year"):
            for k, v in auto_citation(pages, is_web).items():
                e.setdefault(k, v) if e.get(k) else e.__setitem__(k, v)
        header = {
            "id": e["id"], "title": clean_title(e.get("title")),
            "authors": "; ".join(as_list(e.get("authors"))), "year": one_line(e.get("year")),
            "source_file": path.name, "pages": len(pages),
        }
        body = "\n\n".join(f"=== page {i} ===\n{t}" for i, t in enumerate(pages, 1))
        head = "\n".join(f'{k}: "{str(v).replace(chr(34), chr(39))}"' for k, v in header.items())
        (LIB / "texts" / f"{e['id']}.md").write_text(f"---\n{head}\n---\n\n{body}\n", encoding="utf-8")
        e["_has_text"] = True
        full_texts += 1

    missing = sum(1 for e in entries if not e.get("summary") and not e.get("_excerpt"))
    excerpted = sum(1 for e in entries if not e.get("summary") and e.get("_excerpt"))
    if excerpted:
        print(f"{excerpted} documents without a summary are described by an excerpt from their own text.")
    if missing:
        warnings.append(f"{missing} documents have neither a summary nor a usable excerpt. They are still "
                        "fully searchable; a summary in catalog.yaml helps Claude judge relevance.")

    built = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    write_index(config, entries, built)
    write_catalog_json(entries, built, previous_added)
    summary_files = sorted(ROOT.glob("summaries*.yaml"))
    if summary_files:      # published so the skill can append new catalogue batches to them
        (LIB / "summaries").mkdir(exist_ok=True)
        for f in summary_files:
            shutil.copy(f, LIB / "summaries" / f.name)
    style = ROOT / "skill-template" / "style-guide.md"
    if style.exists():     # read live by the skill, so edits apply without re-uploading it
        shutil.copy(style, LIB / "STYLE.md")
        print("House style guide published.")
    n_cases = copy_use_cases()
    if n_cases:
        print(f"{n_cases} use cases published.")
    gaps = write_gaps(config, entries, built, repo)
    if gaps:
        print(f"{gaps} documents have missing or weak catalogue information: see CATALOG_GAPS.md")
    (LIB / "BUILD_INFO.json").write_text(json.dumps(
        {"built": built, "documents": len(entries), "full_texts": full_texts}, indent=2), encoding="utf-8")

    build_skill(config, skill_name, repo, branch, len(entries))

    print(f"Built {len(entries)} documents ({full_texts} with full text) -> library/ and dist/{skill_name}.skill")
    for w in warnings:
        print(f"WARNING: {w}")


def write_catalog_json(entries, built, previous_added):
    """Structured catalogue for filtering by date, year, type or keyword (scripts/list_documents.py)."""
    today = dt.date.today().isoformat()
    docs = []
    for e in entries:
        f = e.get("file")
        added = previous_added.get(f) or e.get("found") or today
        docs.append({
            "id": e["id"], "file": f, "title": clean_title(e.get("title")) or e["id"],
            "authors": as_list(e.get("authors")), "year": e.get("year"), "type": e.get("type"),
            "language": e.get("language"), "keywords": as_list(e.get("keywords")), "link": e.get("link"),
            "listed_on": e.get("listed_on"), "added": str(added)[:10], "full_text": bool(e.get("_has_text")),
            "pages": e.get("_pages") or 0,
            "description": one_line(e.get("summary") or e.get("_excerpt") or "")[:600],
            "description_kind": "summary" if e.get("summary") and not e.get("_auto_summary")
            else "claude summary" if e.get("summary") else (f"excerpt ({e.get('_excerpt_label')})" if e.get("_excerpt") else None),
        })
    (LIB / "catalog.json").write_text(json.dumps({"built": built, "documents": docs}, indent=1, ensure_ascii=False),
                                      encoding="utf-8")


def read_front_matter(text):
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end != -1:
            try:
                return yaml.safe_load(text[4:end]) or {}, text[end + 4:].lstrip("\n")
            except yaml.YAMLError:
                pass
    return {}, text


def copy_use_cases():
    """Publish use-cases/*.md (not starting with _) to library/use-cases/ with an index."""
    src = ROOT / "use-cases"
    files = sorted(p for p in src.glob("*.md") if not p.name.startswith("_")) if src.is_dir() else []
    if not files:
        return 0
    dst = LIB / "use-cases"
    dst.mkdir(parents=True, exist_ok=True)
    lines = ["# Pre-scripted use cases", "",
             "When a request matches one of these (or the user names it), read its file and follow it.", ""]
    names = []
    for p in files:
        meta, _ = read_front_matter(p.read_text(encoding="utf-8"))
        shutil.copy(p, dst / p.name)
        title = meta.get("title") or p.stem.replace("-", " ").capitalize()
        names.append(title)
        lines.append(f"## {title}  (`use-cases/{p.name}`)")
        if meta.get("use_when"):
            lines.append(f"- Use when: {one_line(meta['use_when'])}")
        if meta.get("triggers"):
            lines.append("- Typical requests: " + "; ".join(f'"{t}"' for t in as_list(meta["triggers"])))
        if meta.get("needs"):
            lines.append("- Needs from the user: " + "; ".join(as_list(meta["needs"])))
        lines.append("")
    (dst / "INDEX.md").write_text("\n".join(lines), encoding="utf-8")
    (dst / "names.json").write_text(json.dumps(names, ensure_ascii=False), encoding="utf-8")
    return len(files)


def catalogue_gaps(e):
    """What is missing or weak in a document's catalogue entry, and how urgent it is (0 = most)."""
    if not e.get("_path"):
        return [], 9                       # catalog-only entries are written by hand
    missing, prio = [], 5
    if not e.get("_has_text") or e.get("_low_text"):
        missing.append("readable text (scanned or empty; describe it from its web page)")
        prio = 0
    if not e.get("summary"):
        kind = e.get("_excerpt_label")
        if kind == "summary":
            missing.append("summary (an excerpt from its own summary is shown meanwhile)")
            prio = min(prio, 3)
        elif kind == "introduction":
            missing.append("summary (only an excerpt from its introduction is shown)")
            prio = min(prio, 2)
        else:
            missing.append("summary (only its opening text is shown)")
            prio = min(prio, 1)
    if not e.get("year"):
        missing.append("year")
        prio = min(prio, 4)
    if not as_list(e.get("authors")) and not e.get("_webpage"):
        missing.append("authors (or issuing organisation)")
        prio = min(prio, 4)
    if not e.get("type"):
        missing.append("type")
    return missing, prio


def write_gaps(config, entries, built, repo):
    rows = []
    for e in entries:
        missing, prio = catalogue_gaps(e)
        if missing and prio < 5:
            rows.append({"id": e["id"], "file": e.get("file"), "priority": prio, "missing": missing,
                         "title": clean_title(e.get("title")), "authors": as_list(e.get("authors")),
                         "year": e.get("year"), "type": e.get("type"), "language": e.get("language"),
                         "link": e.get("link"), "listed_on": e.get("listed_on"),
                         "has_text": bool(e.get("_has_text"))})
    rows.sort(key=lambda r: (r["priority"], r["id"]))
    (LIB / "CATALOG_GAPS.json").write_text(json.dumps({"built": built, "documents": rows}, indent=1,
                                                      ensure_ascii=False), encoding="utf-8")
    name = config.get("library_name") or "the library"
    labels = {0: "No readable text", 1: "No summary; only opening text shown",
              2: "No summary; introduction excerpt shown", 3: "No summary; own-summary excerpt shown",
              4: "Summary fine; author or year missing"}
    out = [f"# Catalogue gaps in {name}", "",
           f"Updated {built}. {len(rows)} documents have missing or weak catalogue information.", "",
           "## Filling the next batch", "",
           "In a Claude chat where the library skill is added (code execution on), say:", "",
           f"> Fill the next catalogue batch for the {name}.", "",
           "Claude reads the next documents on this list and gives you an updated `summaries-all.yaml` "
           "with the new entries added at the end. Upload it to the top level of this repository "
           "(**Add file → Upload files**), where it replaces the previous version. The library rebuilds, "
           "and those documents drop off this list.",
           "Entries you write yourself in `catalog.yaml` always take precedence.", "",
           f"Without the skill, say instead: *Clone {repo or 'this repository'} and follow the catalogue-batch "
           "instructions in skill-template/SKILL.md.tmpl.*", ""]
    for p in sorted({r["priority"] for r in rows}):
        group = [r for r in rows if r["priority"] == p]
        out += [f"## {labels[p]} ({len(group)})", "", "| Document | Missing |", "|---|---|"]
        out += [f"| {r['title'] or r['id']} (`{r['file']}`) | {'; '.join(r['missing'])} |" for r in group]
        out.append("")
    (ROOT / "CATALOG_GAPS.md").write_text("\n".join(out), encoding="utf-8")
    return len(rows)


def write_index(config, entries, built):
    name = config.get("library_name") or "Document library"
    out = [f"# {name}: catalog", "",
           f"{len(entries)} documents. Built {built}.",
           "Full texts are in texts/<ID>.md with '=== page N ===' markers (PDF page numbers).", ""]
    for e in sorted(entries, key=lambda e: (str(e.get("year") or "9999"), e["id"])):
        authors = "; ".join(as_list(e.get("authors"))) or "Unknown"
        year = one_line(e.get("year")) or "n.d."
        out.append(f"## {e['id']}")
        title = clean_title(e.get("title")) or e["id"]
        out.append(f"**{authors} ({year}). {title}{'' if title[-1:] in '.?!' else '.'}**")
        meta = []
        for key, label in (("type", "Type"), ("language", "Language"), ("publication", "Published in"),
                           ("found", "Added from website")):
            if e.get(key):
                meta.append(f"{label}: {one_line(e[key])}")
        if e.get("_has_text"):
            meta.append(f"Full text: yes ({e['_pages']} page{'s' if e['_pages'] != 1 else ''})")
        else:
            meta.append("Full text: no (catalog entry only)")
        out.append("- " + " | ".join(meta))
        if e.get("link"):
            out.append(f"- Link: {one_line(e['link'])}")
        if e.get("listed_on"):
            out.append(f"- Listed on: {one_line(e['listed_on'])} (document hosted by a partner website)")
        if as_list(e.get("keywords")):
            out.append(f"- Keywords: {', '.join(as_list(e.get('keywords')))}")
        if e.get("summary"):
            label = "Summary (written by Claude from the document)" if e.get("_auto_summary") else "Summary"
            out.append(f"- {label}: {one_line(e['summary'])}")
        elif e.get("_excerpt"):
            where = {"summary": "the document's own summary", "introduction": "the document's introduction",
                     "text": "the document's opening"}[e["_excerpt_label"]]
            out.append(f"- Excerpt (from {where}, not a curated summary): {e['_excerpt']}")
        elif e.get("_opening"):
            out.append(f"- No summary yet. Opening text: {e['_opening']}...")
        if e.get("notes"):
            out.append(f"- Curator's note: {one_line(e['notes'])}")
        out.append("")
    (LIB / "INDEX.md").write_text("\n".join(out), encoding="utf-8")


def build_skill(config, skill_name, repo, branch, n_docs):
    library_name = one_line(config.get("library_name") or "Document library")
    topics = one_line(config.get("topics") or "the subjects its documents cover")
    about = (config.get("about") or "").strip() or f"A curated library of {n_docs} documents."
    about += f"\n\nIt covers: {topics}."
    languages = one_line(config.get("languages") or "English")

    # claude.ai accepts skill descriptions of at most 200 characters
    limit = int(config.get("description_max_chars") or 200)
    description = one_line(config.get("skill_description") or "")
    if len(description) > limit:
        warnings.append(f"skill_description in library.yaml has {len(description)} characters; claude.ai accepts "
                        f"at most {limit}. Using a shorter automatic description instead.")
        description = ""
    if not description:
        description = (f"Checks the {library_name} ({n_docs} documents) for what it says on the topic at hand, "
                       "with page references; also briefings, draft checks, reading lists and catalogue batches.")
        if len(description) > limit:
            description = f"Searches the {library_name} for what it says on the topic at hand, with page references."
    description = description.replace("<", "(").replace(">", ")")
    if len(description) > limit:
        description = description[:limit - 3].rsplit(" ", 1)[0] + "..."

    out = DIST / skill_name
    shutil.rmtree(out, ignore_errors=True)
    (out / "scripts").mkdir(parents=True)
    tmpl = (TEMPLATE / "SKILL.md.tmpl").read_text(encoding="utf-8")
    for key, val in {"SKILL_NAME": skill_name, "DESCRIPTION": json.dumps(description, ensure_ascii=False),
                     "LIBRARY_NAME": library_name, "ABOUT": about, "LANGUAGES": languages}.items():
        tmpl = tmpl.replace("{{" + key + "}}", val)
    (out / "SKILL.md").write_text(tmpl, encoding="utf-8")
    for script in (TEMPLATE / "scripts").glob("*.py"):
        shutil.copy(script, out / "scripts" / script.name)
    (out / "library.json").write_text(json.dumps(
        {"skill_name": skill_name, "repo": repo, "branch": branch}, indent=2), encoding="utf-8")

    # no copy of the library goes into the skill: it always reads the current version from GitHub
    # (and says so, rather than answering, when GitHub can't be reached)
    if not repo:
        warnings.append("No 'repo' in library.yaml: the skill can't fetch the library and will always report it as unavailable.")

    pkg = DIST / f"{skill_name}.skill"
    with zipfile.ZipFile(pkg, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(out.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                z.write(f, Path(skill_name) / f.relative_to(out))
    with zipfile.ZipFile(pkg) as z:
        n_files = sum(1 for i in z.infolist() if not i.is_dir())
    if n_files > 200:
        warnings.append(f"The .skill file holds {n_files} files; claude.ai accepts at most 200 per skill.")


if __name__ == "__main__":
    sys.exit(main())
