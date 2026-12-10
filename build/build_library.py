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

    files = {p.name: p for p in sorted(DOCS.rglob("*")) if p.is_file() and p.suffix.lower() in SUPPORTED}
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
    drafted = load_yaml("summaries.yaml", {})
    state_path = ROOT / "sources-state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    web = {v["file"]: dict(v, link=u) for u, v in state.items() if v.get("file")}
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
        for source, extra in (("auto", drafted.get(fname) or {}), ("web", web.get(fname) or {})):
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
        if chars < 100 * max(1, len(pages)):
            warnings.append(f"'{path.name}': almost no text (a scanned PDF?). Text recognition is tried on the "
                            "next website check; if it stays empty, add a summary in catalog.yaml.")
        if chars == 0:
            continue
        e["_opening"] = one_line(" ".join(pages))[:500]
        header = {
            "id": e["id"], "title": one_line(e.get("title")),
            "authors": "; ".join(as_list(e.get("authors"))), "year": one_line(e.get("year")),
            "source_file": path.name, "pages": len(pages),
        }
        body = "\n\n".join(f"=== page {i} ===\n{t}" for i, t in enumerate(pages, 1))
        head = "\n".join(f'{k}: "{str(v).replace(chr(34), chr(39))}"' for k, v in header.items())
        (LIB / "texts" / f"{e['id']}.md").write_text(f"---\n{head}\n---\n\n{body}\n", encoding="utf-8")
        e["_has_text"] = True
        full_texts += 1

    missing = sum(1 for e in entries if not e.get("summary"))
    if missing:
        warnings.append(f"{missing} documents have no summary yet. They are fully searchable; a summary "
                        "(in catalog.yaml, or drafted automatically with an API key) helps Claude judge relevance.")

    built = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    write_index(config, entries, built)
    (LIB / "BUILD_INFO.json").write_text(json.dumps(
        {"built": built, "documents": len(entries), "full_texts": full_texts}, indent=2), encoding="utf-8")

    build_skill(config, skill_name, repo, branch, len(entries))

    print(f"Built {len(entries)} documents ({full_texts} with full text) -> library/ and dist/{skill_name}.skill")
    for w in warnings:
        print(f"WARNING: {w}")


def write_index(config, entries, built):
    name = config.get("library_name") or "Document library"
    out = [f"# {name}: catalog", "",
           f"{len(entries)} documents. Built {built}.",
           "Full texts are in texts/<ID>.md with '=== page N ===' markers (PDF page numbers).", ""]
    for e in sorted(entries, key=lambda e: (str(e.get("year") or "9999"), e["id"])):
        authors = "; ".join(as_list(e.get("authors"))) or "Unknown"
        year = one_line(e.get("year")) or "n.d."
        out.append(f"## {e['id']}")
        title = one_line(e.get("title")) or e["id"]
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
            label = "Summary (drafted automatically)" if e.get("_auto_summary") else "Summary"
            out.append(f"- {label}: {one_line(e['summary'])}")
        elif e.get("_opening"):
            out.append(f"- No summary yet. Opening text: {e['_opening']}...")
        if e.get("notes"):
            out.append(f"- Curator's note: {one_line(e['notes'])}")
        out.append("")
    (LIB / "INDEX.md").write_text("\n".join(out), encoding="utf-8")


def build_skill(config, skill_name, repo, branch, n_docs):
    library_name = one_line(config.get("library_name") or "Document library")
    topics = one_line(config.get("topics") or "the subjects its documents cover")
    about = (config.get("about") or "").strip() or f"A curated library of {n_docs} documents on {topics}."
    languages = one_line(config.get("languages") or "English")

    description = (
        f"Checks the library \"{library_name}\" ({n_docs} documents on {topics}) for documents relevant to the "
        "current conversation, and reports which ones speak to it, with key passages and page references, a synthesis, "
        "and gaps. Use whenever the conversation touches these topics, the user asks what the library, our documents or "
        "the sources say about something, wants evidence or literature from the library, or is drafting or arguing "
        "something the library might support or contradict, even without naming the library."
    )
    description = description.replace("<", "(").replace(">", ")")
    if len(description) > 1024:
        warnings.append("Skill description over 1024 characters and was cut off; shorten 'topics' in library.yaml.")
        description = description[:1020] + "..."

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

    snap = out / "library"
    snap.mkdir()
    shutil.copy(LIB / "INDEX.md", snap / "INDEX.md")
    shutil.copy(LIB / "BUILD_INFO.json", snap / "BUILD_INFO.json")
    if config.get("bundle_fulltext", True):
        shutil.copytree(LIB / "texts", snap / "texts")
    else:
        (snap / "texts").mkdir()

    if not repo:
        warnings.append("No 'repo' in library.yaml: the skill will only ever use its bundled snapshot.")

    pkg = DIST / f"{skill_name}.skill"
    with zipfile.ZipFile(pkg, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(out.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                z.write(f, Path(skill_name) / f.relative_to(out))
    size_mb = pkg.stat().st_size / 1e6
    if size_mb > 25:
        warnings.append(f"The .skill file is {size_mb:.0f} MB, which may be too large to upload. "
                        "Set 'bundle_fulltext: false' in library.yaml to bundle only the catalog "
                        "(full texts are then read live from GitHub).")


if __name__ == "__main__":
    sys.exit(main())
