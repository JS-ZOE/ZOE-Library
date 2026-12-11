#!/usr/bin/env python3
"""Check the websites listed under 'sources' in library.yaml and download new documents.

Run from the repository root:   python build/fetch_sources.py

For each source it starts at the given page and follows links on the same site
(max_depth 0: only the start page; 1: also the pages it links to; ...), optionally
only links containing a 'follow' pattern, collecting:
  - PDF files (links ending in .pdf, or served as application/pdf)
  - web pages matching 'pages', saved as text
  - web pages matching 'pages_if_no_pdf', saved as text only when no document was
    found for them (neither on the site nor on a partner site)
  - with partner_documents: true, documents that those pages link on other websites
    ("Download here" -> a partner's page or PDF). A PDF is taken directly; on a partner's
    web page the PDF it offers is taken, or else the page's text. Anything that can't be
    fetched is listed in MANUAL_UPLOADS_NEEDED.md for uploading by hand to documents/manual/.
Pages looked at in earlier runs are not visited again unless recheck_known_pages is true.
Failed partner documents are retried on the next runs (up to 3 attempts).

New or changed documents go to documents/web/. What has been seen is recorded in
sources-state.json, so each run only downloads what is new. It respects robots.txt and
waits between requests.
"""
import datetime as dt
import hashlib
import json
import re
import sys
import time
import unicodedata
from collections import deque
from pathlib import Path
from urllib import robotparser
from urllib.parse import urljoin, urldefrag, urlparse

import requests
import yaml
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_library  # noqa: E402
from build_library import clean, low_text, pdf_pages  # noqa: E402
from urllib.parse import unquote  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "documents" / "web"
MANUAL = ROOT / "documents" / "manual"
STATE_FILE = ROOT / "sources-state.json"
MANUAL_LIST = ROOT / "MANUAL_UPLOADS_NEEDED.md"
REPORT_FILE = ROOT / "fetch-report.json"
MAX_ATTEMPTS = 3
SOCIAL = ("linkedin.", "twitter.", "x.com", "bsky.", "facebook.", "instagram.", "youtube.", "youtu.be",
          "mastodon", "wa.me", "t.me", "xing.", "tiktok.", "threads.net", "whatsapp.", "mailchi.mp")
DOWNLOAD_WORDS = re.compile(
    r"download|herunterladen|\bpdf\b|full (report|paper|study|text)|read (the )?(full |whole )?"
    r"(report|paper|study|publication|brief)|zur (studie|publikation)|zum (bericht|papier)|"
    r"\bhere\b|\bhier\b|\bstudie\b|\bpublication\b|\bpublikation\b|\breport\b|\bbericht\b|\bpaper\b",
    re.I)
UA = "LibrarySkillBot/1.0 (+builds a reading index for a Claude skill)"
KEEP_PDFS = False        # set from library.yaml: keep_website_pdfs
KEEP_UPLOADED_PDFS = False   # set from library.yaml: keep_uploaded_pdfs
PARTNER_SKIP = []        # set from library.yaml: partner_skip
MAX_PDF_MB = 45          # GitHub refuses files over 100 MB; keep well below
SKIP_EXT = (".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".zip", ".mp3", ".mp4",
            ".mov", ".css", ".js", ".ico", ".xml", ".rss", ".doc", ".xls", ".xlsx", ".ppt", ".pptx")


def slug(text, n=70):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:n] or "doc"


def norm(url):
    url, _ = urldefrag(url)
    return url.rstrip("/") if urlparse(url).path not in ("", "/") else url


def matches(url, patterns):
    return any(p in url for p in patterns)


class Fetcher:
    def __init__(self, delay):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = UA
        self.delay = delay
        self.robots = {}
        self.last = 0.0

    def allowed(self, url):
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        if base not in self.robots:
            rp = robotparser.RobotFileParser()
            try:
                r = self.s.get(base + "/robots.txt", timeout=20)
                rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            except requests.RequestException:
                rp.parse([])
            self.robots[base] = rp
        return self.robots[base].can_fetch(UA, url)

    def get(self, url, **kw):
        wait = self.delay - (time.time() - self.last)
        if wait > 0:
            time.sleep(wait)
        self.last = time.time()
        return self.s.get(url, timeout=60, **kw)


def page_text(soup):
    for tag in soup(["script", "style", "nav", "header", "footer", "aside", "form", "noscript"]):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.body or soup
    text = main.get_text("\n")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


GENERIC_LINK = {"", "download", "download here", "here", "pdf", "publication", "publikation", "read more",
                "mehr", "more", "full report", "report", "hier", "herunterladen", "download pdf"}


def page_title(soup):
    h1 = soup.find("h1")
    t = h1.get_text(" ", strip=True) if h1 else ""
    if not t and soup.title and soup.title.string:
        t = re.split(r"\s+[|–-]\s+", soup.title.string.strip())[0]
    return t.strip()


def doc_title(link_text, parent_title, depth):
    link_text = (link_text or "").strip()
    if depth == 0 or not parent_title:
        return link_text or None
    if link_text.lower() in GENERIC_LINK or link_text == parent_title or \
            re.search(r"download|herunterladen|read the full|full report|click here", link_text, re.I):
        return parent_title
    return f"{parent_title} ({link_text})"


def crawl(src, f, state, report):
    start = src["url"]
    host = urlparse(start).netloc
    depth_max = int(src.get("max_depth", 1))
    max_pages = int(src.get("max_pages", 300))
    include, exclude = src.get("include") or [], src.get("exclude") or []
    follow = src.get("follow") or []
    page_pats = src.get("pages") or []
    fallback_pats = src.get("pages_if_no_pdf") or []
    recheck = bool(src.get("recheck_known_pages", False))
    partners = src.get("partner_documents", False)   # true: only for pages without their own PDF; "always"

    queue, seen, visited = deque([(start, 0)]), {norm(start)}, 0
    pdfs = {}   # url -> title
    while queue and visited < max_pages:
        url, depth = queue.popleft()
        if depth > 0 and not recheck and state.get(url, {}).get("visited"):
            report["known_skipped"] += 1      # looked at in an earlier week
            continue
        if not f.allowed(url):
            report["robots_skipped"] += 1
            continue
        try:
            r = f.get(url)
        except requests.RequestException as e:
            report["errors"].append(f"{url}: {e}")
            continue
        visited += 1
        ctype = r.headers.get("content-type", "")
        if "application/pdf" in ctype:
            pdfs.setdefault(url, None)
            continue
        if r.status_code != 200 or "html" not in ctype:
            if r.status_code != 200:
                report["errors"].append(f"{url}: status {r.status_code}")
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        title = page_title(soup)

        page_pdfs = 0
        for a in soup.find_all("a", href=True):
            # resolve against the final address (after redirects), keeping its trailing slash
            link = urldefrag(urljoin(r.url, a["href"].strip()))[0]
            p = urlparse(link)
            if p.scheme not in ("http", "https"):
                continue
            low = p.path.lower()
            if p.netloc != host:
                continue    # partner links are handled below, from the page's main content
            if exclude and matches(link, exclude):
                continue
            if low.endswith(".pdf"):
                if not include or matches(link, include):
                    page_pdfs += 1
                    if norm(link) not in seen:
                        seen.add(norm(link))
                        pdfs[link] = doc_title(a.get_text(" ", strip=True), title, depth)
                continue
            if norm(link) in seen or low.endswith(SKIP_EXT):
                continue
            seen.add(norm(link))
            if depth < depth_max and (not follow or matches(link, follow)):
                queue.append((link, depth + 1))

        partner_ok = 0
        if depth > 0 and partners and (partners == "always" or page_pdfs == 0):
            for link, text in partner_links(soup, r.url, host):
                if fetch_partner(link, text, url, title, f, state, report):
                    partner_ok += 1

        if depth > 0:
            wanted = (page_pats and matches(url, page_pats)) or \
                     (fallback_pats and matches(url, fallback_pats) and page_pdfs == 0 and partner_ok == 0)
            if wanted and not matches(url, exclude):
                save_page(url, title, soup, state, report)
            record(state, url, visited=True)
    report["pages_visited"] += visited

    for url, title in pdfs.items():
        save_pdf(url, title, f, state, report)


def record(state, url, **fields):
    entry = state.setdefault(url, {"first_seen": dt.date.today().isoformat()})
    entry.update(fields)
    entry["last_checked"] = dt.date.today().isoformat()
    return entry


def unique_name(stem, ext, state, url):
    existing = state.get(url, {}).get("file")
    if existing:
        return existing
    taken = {v.get("file") for v in state.values()}
    name, i = f"{stem}{ext}", 2
    while name in taken or (OUT / name).exists():
        name, i = f"{stem}-{i}{ext}", i + 1
    return name


def save_pdf(url, link_text, f, state, report, extra=None, quiet=False):
    """Download a PDF and store it. Returns (ok, reason)."""
    extra = extra or {}
    known = state.get(url)

    def fail(reason):
        if not quiet:
            report["errors"].append(f"{url}: {reason}")
        return False, reason

    if known and known.get("file") and (OUT / known["file"]).exists():
        # already have it; re-download only when the server says it changed
        try:
            h = f.s.head(url, timeout=30, allow_redirects=True)
            same = (known.get("etag") and h.headers.get("etag") == known.get("etag")) or \
                   (known.get("length") and h.headers.get("content-length") == known.get("length")
                    and h.headers.get("last-modified") == known.get("last_modified"))
            if same or not (h.headers.get("etag") or h.headers.get("last-modified")):
                record(state, url)
                return True, None
        except requests.RequestException:
            record(state, url)
            return True, None
    host = urlparse(url).netloc
    if not f.allowed(url):
        report["robots_skipped"] += 1
        return fail(f"{host} asks automated visitors not to download this (robots.txt)")
    try:
        r = f.get(url, stream=True)
        size = int(r.headers.get("content-length") or 0)
        if size > MAX_PDF_MB * 1e6:
            return fail(f"the file is {size / 1e6:.0f} MB, too large to store")
        data = r.content
    except requests.RequestException as e:
        return fail(f"could not reach {host} ({type(e).__name__})")
    if r.status_code != 200:
        return fail(status_reason(host, r.status_code))
    if not data.startswith(b"%PDF"):
        return fail("the link does not lead to a PDF file")
    digest = hashlib.sha256(data).hexdigest()
    if known and known.get("sha256") == digest:
        record(state, url, etag=r.headers.get("etag"), length=r.headers.get("content-length"),
               last_modified=r.headers.get("last-modified"))
        return True, None
    twin = next((u for u, v in state.items() if u != url and v.get("sha256") == digest and v.get("file")), None)
    if twin:
        record(state, url, duplicate_of=state[twin]["file"], sha256=digest, **extra)
        report["duplicates"] += 1
        return True, None
    stem = slug(unquote(Path(urlparse(url).path).stem))
    OUT.mkdir(parents=True, exist_ok=True)
    if KEEP_PDFS:
        name = unique_name(stem, ".pdf", state, url)
        (OUT / name).write_bytes(data)
    else:
        # store only the extracted text, page by page (text recognition for scans); the original stays online
        try:
            pages = pdf_pages(data)
        except Exception as e:
            return fail(f"the PDF could not be read ({type(e).__name__})")
        name = unique_name(stem, ".md", state, url)
        body = "\n\n".join(f"=== page {i} ===\n{t}" for i, t in enumerate(pages, 1))
        (OUT / name).write_text(f"# {link_text or stem}\n\nSource: {url}\n\n{body}\n", encoding="utf-8")
    fields = dict(kind="pdf", sha256=digest, ocr_checked=True, title=link_text or None, etag=r.headers.get("etag"),
                  length=r.headers.get("content-length"), last_modified=r.headers.get("last-modified"))
    fields.update(extra)
    record(state, url, file=name, **fields)
    report["updated" if known and known.get("file") else "new"].append(f"{name}  <-  {url}")
    return True, None


def status_reason(host, code):
    if code in (401, 403):
        return f"{host} refused access (status {code}): it may block automated downloads or need a login"
    if code == 404:
        return "the link is broken (status 404)"
    if code == 429:
        return f"{host} is limiting automated requests (status 429); will retry next run"
    return f"{host} answered with status {code}"


# ---------- partner documents ----------

def partner_links(soup, page_url, host):
    """Links in the page's main content that look like they lead to the document on another site."""
    soup = BeautifulSoup(str(soup), "html.parser")
    for tag in soup(["nav", "header", "footer", "aside", "script", "style", "form"]):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.body or soup
    out, seen = [], set()
    for a in main.find_all("a", href=True):
        link = urldefrag(urljoin(page_url, a["href"].strip()))[0]
        p = urlparse(link)
        if p.scheme not in ("http", "https") or p.netloc == host or any(x in p.netloc for x in SOCIAL):
            continue
        if matches(link, PARTNER_SKIP):
            continue
        text = a.get_text(" ", strip=True)
        if p.path.lower().endswith(".pdf") or "doi.org" in p.netloc or DOWNLOAD_WORDS.search(text) \
                or DOWNLOAD_WORDS.search(a.get("title", "")):
            if link not in seen and not p.path.lower().endswith(SKIP_EXT):
                seen.add(link)
                out.append((link, text))
    return out


def manual_stem(parent_url):
    path = urlparse(parent_url).path.strip("/").split("/")
    return slug(path[-1] if path and path[-1] else parent_url)


def manual_file(stem):
    """A hand-uploaded document with this name anywhere in documents/ (outside documents/web/)."""
    docs = ROOT / "documents"
    if docs.is_dir():
        for p in docs.rglob(f"{stem}.*"):
            if OUT not in p.parents and p.suffix.lower() in (".pdf", ".docx", ".md", ".txt"):
                return p
    return None


def fetch_partner(url, link_text, parent_url, parent_title, f, state, report):
    """Fetch a document a publication page links on another website. Returns True on success."""
    entry = state.get(url, {})
    stem = entry.get("manual_stem") or manual_stem(parent_url)
    base = dict(kind="partner", via=parent_url, via_title=parent_title, manual_stem=stem)
    if manual_file(stem):
        record(state, url, status="uploaded by hand", **base)
        return True
    if entry.get("status") == "ok":
        return True
    if entry.get("status") == "failed" and entry.get("attempts", 0) >= MAX_ATTEMPTS:
        return False
    report["partner_tried"] += 1
    host = urlparse(url).netloc
    title = parent_title or link_text

    def failed(reason):
        attempts = entry.get("attempts", 0) + 1
        record(state, url, status="failed", reason=reason, attempts=attempts, **base)
        if attempts == 1:
            report["partner_new_failures"].append(f"{parent_title or parent_url}: {url} ({reason})")
        return False

    if not f.allowed(url):
        return failed(f"{host} asks automated visitors not to download this (robots.txt)")
    try:
        r = f.get(url, allow_redirects=True)
    except requests.RequestException as e:
        return failed(f"could not reach {host} ({type(e).__name__})")
    if r.status_code != 200:
        return failed(status_reason(host, r.status_code))

    ctype = r.headers.get("content-type", "")
    if "application/pdf" in ctype or r.content[:4] == b"%PDF":
        ok, reason = save_pdf(r.url, title, f, state, report, extra=base, quiet=True)
        record(state, url, status="ok" if ok else "failed", **base)
        return ok or failed(reason)
    if "html" not in ctype:
        return failed(f"the link leads to a {ctype.split(';')[0] or 'unknown'} file, not a PDF or web page")

    soup = BeautifulSoup(r.text, "html.parser")
    reasons = []
    for pdf_url in partner_pdf_candidates(soup, r.url)[:3]:
        ok, reason = save_pdf(pdf_url, title, f, state, report, extra=base, quiet=True)
        if ok:
            record(state, url, status="ok", document=pdf_url, **base)
            return True
        reasons.append(reason)
    if reasons:
        return failed(f"found a PDF on {host} but could not download it: {reasons[0]}")

    text = page_text(BeautifulSoup(r.text, "html.parser"))
    if len(text) >= 1500:
        name = unique_name(slug(title or host), ".md", state, url)
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / name).write_text(f"# {title}\n\nSource: {r.url}\n\n{text}\n", encoding="utf-8")
        record(state, url, status="ok", file=name, title=title,
               sha256=hashlib.sha256(text.encode()).hexdigest(), **dict(base, kind="partner-page"))
        report["new"].append(f"{name}  <-  {url} (text of the partner's page)")
        return True
    return failed(f"no PDF found on {host}, and the page has too little text to keep "
                  "(it may need JavaScript or a login)")


def partner_pdf_candidates(soup, page_url):
    found = []
    meta = soup.find("meta", attrs={"name": "citation_pdf_url"})
    if meta and meta.get("content"):
        found.append(urljoin(page_url, meta["content"]))
    clean_soup = BeautifulSoup(str(soup), "html.parser")
    for tag in clean_soup(["nav", "header", "footer", "aside", "script", "style"]):
        tag.decompose()
    main = clean_soup.find("main") or clean_soup.find("article") or clean_soup.body or clean_soup
    pdf_links, download_links = [], []
    for a in main.find_all("a", href=True):
        link = urldefrag(urljoin(page_url, a["href"].strip()))[0]
        if urlparse(link).scheme not in ("http", "https"):
            continue
        text = a.get_text(" ", strip=True) + " " + a.get("title", "")
        if urlparse(link).path.lower().endswith(".pdf"):
            (pdf_links.insert(0, link) if DOWNLOAD_WORDS.search(text) else pdf_links.append(link))
        elif re.search(r"download", link + text, re.I) and not urlparse(link).path.lower().endswith(SKIP_EXT):
            download_links.append(link)
    for link in pdf_links + download_links:
        if link not in found:
            found.append(link)
    return found


def ocr_backfill(state, f, report):
    """Re-read, with text recognition, PDFs collected earlier that came out (almost) empty."""
    if KEEP_PDFS:
        return    # the build reads (and recognises) the stored PDFs itself
    for url, v in state.items():
        name = v.get("file")
        if not name or not name.endswith(".md") or v.get("ocr_checked") or v.get("kind") not in ("pdf", "partner"):
            continue
        path = OUT / name
        if not path.exists():
            continue
        v["ocr_checked"] = True
        text = path.read_text(encoding="utf-8")
        pages = re.split(r"^=== page \d+ ===$", text, flags=re.M)[1:]
        if not pages or not low_text(pages):
            continue
        try:
            r = f.get(url)
            new = pdf_pages(r.content) if r.status_code == 200 and r.content[:4] == b"%PDF" else None
        except Exception:
            new = None
        if new and sum(len(t) for t in new) > sum(len(t.strip()) for t in pages) + 50:
            head = text.split("=== page 1 ===", 1)[0]
            body = "\n\n".join(f"=== page {i} ===\n{t}" for i, t in enumerate(new, 1))
            path.write_text(head + body + "\n", encoding="utf-8")
            v["ocr"] = True
            report["ocr"].append(name)


def convert_uploads():
    """Turn PDFs uploaded by hand (anywhere in documents/ except documents/web/) into page-marked .md text
    files with the same name, and remove the PDF, so the repository keeps only text. A PDF whose text
    can't be read (even with text recognition) is left as it is."""
    docs = ROOT / "documents"
    if KEEP_UPLOADED_PDFS or not docs.is_dir():
        return [], []
    done, kept = [], []
    for path in sorted(docs.rglob("*")):
        if not path.is_file() or path.suffix.lower() != ".pdf" or OUT in path.parents:
            continue
        try:
            pages = pdf_pages(path.read_bytes())
        except Exception as e:
            kept.append(f"{path.relative_to(ROOT)} (could not be read: {type(e).__name__})")
            continue
        if not pages or low_text(pages):
            kept.append(f"{path.relative_to(ROOT)} (almost no readable text)")
            continue
        body = "\n\n".join(f"=== page {i} ===\n{t}" for i, t in enumerate(pages, 1))
        target = path.with_suffix(".md")
        target.write_text(f"# {path.stem}\n\nSource: uploaded by hand as {path.name}\n\n{body}\n",
                          encoding="utf-8")
        path.unlink()
        done.append(f"{path.relative_to(ROOT)} -> {target.name} ({len(pages)} pages)")
    for line in done:
        print(f"Stored the text of an uploaded PDF: {line}")
    for line in kept:
        print(f"WARNING: kept an uploaded PDF as it is: {line}")
    return done, kept


def write_manual_list(state):
    rows = []
    for url, v in sorted(state.items(), key=lambda kv: kv[1].get("first_seen", "")):
        if v.get("kind") != "partner" or v.get("status") != "failed" or manual_file(v["manual_stem"]) \
                or matches(url, PARTNER_SKIP):
            continue
        rows.append(f"| [{v.get('via_title') or v['via']}]({v['via']}) | {url} | {v.get('reason', '')} "
                    f"| `documents/manual/{v['manual_stem']}.pdf` |")
    head = ("# Documents to upload by hand\n\n"
            "The weekly check could not fetch these documents from partner websites. To add one:\n\n"
            "1. Open the document link in your browser and download the document.\n"
            "2. Rename the file to the name in the last column (keep `.pdf`, or use `.docx`, `.md` or `.txt`).\n"
            "3. In the repository, open the `documents/manual` folder (or `documents` if it doesn't exist), "
            "click **Add file → Upload files**, drop it in, and commit.\n\n"
            "The next run links it to its publication and removes it from this list.\n\n")
    if rows:
        body = "| Publication | Document link | Problem | Upload as |\n|---|---|---|---|\n" + "\n".join(rows) + "\n"
    else:
        body = "Nothing to upload by hand right now.\n"
    MANUAL_LIST.write_text(head + body, encoding="utf-8")
    return len(rows)


def save_page(url, title, soup, state, report):
    text = page_text(BeautifulSoup(str(soup), "html.parser"))
    if len(text) < 300:
        return
    digest = hashlib.sha256(text.encode()).hexdigest()
    known = state.get(url)
    if known and known.get("sha256") == digest:
        record(state, url)
        return
    name = unique_name(slug(title or urlparse(url).path), ".md", state, url)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(f"# {title or url}\n\nSource: {url}\n\n{text}\n", encoding="utf-8")
    record(state, url, file=name, kind="page", sha256=digest, title=title or None)
    report["updated" if known else "new"].append(f"{name}  <-  {url}")


def main():
    config = yaml.safe_load((ROOT / "library.yaml").read_text(encoding="utf-8")) or {}
    sources = config.get("sources") or []
    if not sources:
        print("No sources in library.yaml; nothing to check.")
        return
    global KEEP_PDFS, KEEP_UPLOADED_PDFS, PARTNER_SKIP
    KEEP_PDFS = bool(config.get("keep_website_pdfs", False))
    KEEP_UPLOADED_PDFS = bool(config.get("keep_uploaded_pdfs", False))
    PARTNER_SKIP = list(config.get("partner_skip") or [])
    build_library.OCR_LANGS = config.get("ocr_languages") or build_library.OCR_LANGS
    state = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {}
    convert_uploads()
    if "--list-only" in sys.argv:
        # no website visits: just refresh MANUAL_UPLOADS_NEEDED.md (e.g. after a manual upload)
        n = write_manual_list(state)
        print(f"{n} partner documents still need uploading by hand." if n else "No manual uploads needed.")
        return
    report = {"new": [], "updated": [], "errors": [], "pages_visited": 0, "robots_skipped": 0,
              "known_skipped": 0, "duplicates": 0, "partner_tried": 0, "partner_new_failures": [], "ocr": []}
    f = Fetcher(delay=float(config.get("request_delay_seconds", 1.5)))
    for src in sources:
        if isinstance(src, str):
            src = {"url": src}
        print(f"Checking {src['url']} ...")
        crawl(src, f, state, report)

    # retry partner documents that failed in earlier runs (pages already visited aren't reopened)
    for url, v in list(state.items()):
        if v.get("kind") == "partner" and v.get("status") == "failed" and not matches(url, PARTNER_SKIP) \
                and v.get("attempts", 0) < MAX_ATTEMPTS and v.get("last_checked") != dt.date.today().isoformat():
            fetch_partner(url, "", v["via"], v.get("via_title"), f, state, report)
    ocr_backfill(state, f, report)
    open_manual = write_manual_list(state)
    REPORT_FILE.write_text(json.dumps({"new_partner_failures": len(report["partner_new_failures"]),
                                       "manual_uploads_needed": open_manual}), encoding="utf-8")
    STATE_FILE.write_text(json.dumps(state, indent=1, sort_keys=True, ensure_ascii=False), encoding="utf-8")

    print(f"Visited {report['pages_visited']} pages "
          f"(skipped {report['known_skipped']} already checked in earlier runs).")
    print(f"New documents: {len(report['new'])}")
    for line in report["new"]:
        print(f"  + {line}")
    if report["updated"]:
        print(f"Changed documents: {len(report['updated'])}")
        for line in report["updated"]:
            print(f"  ~ {line}")
    if report["duplicates"]:
        print(f"Skipped {report['duplicates']} PDFs identical to ones already in the library.")
    if report["ocr"]:
        print(f"Text recognition (OCR) recovered the text of {len(report['ocr'])} scanned PDFs: " + ", ".join(report["ocr"]))
    if report["partner_tried"]:
        print(f"Partner websites: tried {report['partner_tried']} document links.")
    for line in report["partner_new_failures"]:
        print(f"ERROR: could not fetch partner document: {line}")
    if open_manual:
        print(f"{open_manual} partner documents need uploading by hand: see MANUAL_UPLOADS_NEEDED.md")
    if report["robots_skipped"]:
        print(f"Skipped {report['robots_skipped']} addresses that the site's robots.txt asks bots to avoid.")
    for e in report["errors"][:30]:
        print(f"WARNING: {e}")


if __name__ == "__main__":
    sys.exit(main())
