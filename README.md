# Document library skill for Claude

This repository is a library of documents that Claude can consult. When the skill is added to Claude, Claude checks the library whenever a conversation touches its topics, or when someone asks "what does the library say about...". It reports which documents are relevant and why, key passages with page numbers, a synthesis, and tensions or gaps. When nothing relevant is there, it says so.

**How it stays up to date:** you add documents here, in the browser. GitHub then extracts their text and rebuilds the catalog automatically. Whenever someone uses the skill, Claude fetches the current catalog and texts from this repository, so everyone who has the skill sees new documents without downloading anything again. A snapshot is also bundled inside the skill as a fallback for when GitHub can't be reached.

---

## One-time setup (about 15 minutes)

1. **Create the repository.** Sign in to github.com, click **New repository**, give it a name, choose **Public**, and create it. (Public is needed so Claude on other people's accounts can read it without a password. See "Rights" below.)
2. **Upload this template.** On the empty repository page, click **uploading an existing file**, and drag in all the files and folders from this template, including the `.github` folder (on a Mac, press Cmd+Shift+. in Finder to see it). Commit.
3. **Edit `library.yaml`.** Click the file, then the pencil icon. Fill in the name, a short "about", the topics, and the languages. Commit. The `topics` line matters most: it's how Claude knows when the library is relevant.
4. **Allow the build to save its results.** Go to **Settings → Actions → General → Workflow permissions**, select **Read and write permissions**, and save.
5. Delete the example entries in `catalog.yaml` once you've added your own.

## Adding documents

1. Open the `documents` folder, click **Add file → Upload files**, drag in PDFs, Word files (.docx), Markdown or text files, and commit. (Browser uploads are limited to 25 MB per file.)
2. Add an entry for each one to `catalog.yaml` (title, authors, year, keywords and especially a summary). Documents without an entry are still searched, but a summary helps Claude judge relevance much better.
3. That's it. Open the **Actions** tab to watch the build (2 to 3 minutes). Its summary lists any warnings, such as a scanned PDF with no readable text or a document missing a catalog entry.

**Tip:** to write catalog entries quickly, give Claude the PDF and ask: "Draft a catalog.yaml entry for this document, following this format:" and paste an existing entry.

**Scanned PDFs** contain images of text, not text. The build runs text recognition (OCR, in the languages set by `ocr_languages`) on them automatically. If a document still comes out empty, add a catalog entry with a good summary.

**Removing or changing a document:** delete or replace the file in `documents/` and update `catalog.yaml`. The library is rebuilt from scratch each time.

## Collecting documents from a website automatically (optional)

The repository can check one or more websites every week and add any new PDFs it finds, and optionally new web pages saved as text.

1. In `library.yaml`, list under `sources` the pages that list the documents (a publications page, say). This copy is already set up for the ZOE Institute's English and German publication lists and its English news page. Commit.
2. To test it right away, open the **Actions** tab, choose **Update library**, and click **Run workflow**. The run summary lists what it found.
3. After that it runs by itself every Monday morning. When it finds something new, it saves the document's text to `documents/web/` (page by page, with a link back to the original), rebuilds the library, and updates the skill. When nothing is new, nothing changes. Set `keep_website_pdfs: true` in `library.yaml` if you also want the PDF files themselves stored in the repository.

Tuning (see the comments in `library.yaml`):
- `max_depth`: 0 if the PDFs are linked directly on the list page; 1 if the list links to one page per document, which links the PDF.
- `follow`: only open links whose address contains this, so it doesn't wander into menus and team pages.
- `include`: only keep PDFs whose address contains this (for example `"/wp-content/uploads/"`).
- `pages`: save matching web pages as text (news posts, blog entries).
- `partner_documents: true`: when a publication page has no PDF of its own but links its document on another website ("Download here" → a partner's page or PDF), fetch it from there. A PDF is taken directly; from a partner's web page, the PDF it offers is taken, or otherwise the page's text. (`always`: also for pages that do have their own PDF.)
- `partner_skip` (applies to all sources): partner links never to fetch, such as `doi.org` (journal publishers block automated downloads, and their articles may not be republished). The publication page is kept instead, and these links never appear on the manual-upload list.
- `pages_if_no_pdf`: save a matching page as text only when no document could be found for it, so the publication is still in the library with its summary.
- `exclude`: never follow addresses containing this.

After the first run, each weekly check only opens the list pages and anything new on them, so it's quick and light on the website. The check reads the site's robots.txt and does what it asks, waits between requests, and never leaves that website.

Some sites build their pages with JavaScript, hide documents behind a login or a "download" form, or block automated visitors. The check can't see those documents. If the run summary shows "New documents: 0" for a site that clearly has documents, that is probably why.

**When a partner document can't be fetched.** Some partner sites block automated downloads, need a login, ask bots to stay away (robots.txt), or only show content with JavaScript. When that happens:

- the run is marked as failed (red ✗ in the Actions tab, and GitHub emails you), with the reason for each document. The library is still updated with everything else;
- the document is added to **`MANUAL_UPLOADS_NEEDED.md`** in the repository, with the link, the reason, and the file name to use;
- the publication's summary page is kept in the library in the meantime;
- it is retried on the next two weekly runs, without raising the alarm again.

To add it by hand: download it in your browser, rename it as shown in `MANUAL_UPLOADS_NEEDED.md`, and upload it to the `documents/manual` folder (**Add file → Upload files**). The library is rebuilt right away, the document is linked to its publication, the summary page is replaced, and it disappears from the list.

**Summaries.** Every document is fully searchable. For the catalog, which Claude reads first to pick candidates, each document is described by, in order of preference:

1. your own entry in `catalog.yaml`;
2. a summary in `summaries.yaml` (written by Claude in a chat, or drafted automatically if you add an API key, see below);
3. otherwise, an automatic excerpt from the document's own executive summary, abstract, introduction or opening. No setup or API needed.

Authors and year are also picked up automatically from "Please cite as ..." lines and publication dates where the document has them.

**Filling the catalogue in batches, via chat (no API key).** Each build writes `CATALOG_GAPS.md`: every document with a missing or weak summary, author, year or type, most urgent first. To work through it, say in a Claude chat where the skill is added: *"Fill the next catalogue batch for the ZOE Institute library."* Claude reads the next dozen documents on the list and gives you a file named `summaries-batch-<date>.yaml`. Upload it to the top level of the repository. The library rebuilds and those documents drop off the list. Say "another batch" for more in the same chat. You can correct any entry in those files, and anything in `catalog.yaml` takes precedence.

*Optional:* with an Anthropic API key saved as a repository secret named `ANTHROPIC_API_KEY` (**Settings → Secrets and variables → Actions → New repository secret**), new documents get a summary drafted automatically each week, paid per use.

GitHub pauses scheduled runs in public repositories after 60 days without any activity. If that happens, you'll get an email; re-enable the workflow in the **Actions** tab.

## Pre-scripted use cases

Besides answering "what does the library say about X?", the skill follows the scripted tasks in the `use-cases` folder whenever a request matches one:

| Use case | Ask for example | You get |
|---|---|---|
| Position check | "What is ZOE's position on the EU fiscal rules?" | where ZOE stands now, a dated timeline of how the position developed, core arguments, tensions |
| Draft check | "Check my draft against the ZOE library" + the text | a claim-by-claim table (supported / partly / contradicted / not covered), fixes, citations to add |
| Briefing note | "Write a one-page briefing on industrial policy for a meeting with the ministry" | key messages, findings, recommendations and gaps, all with references |
| Reading list | "What should I read on beyond-GDP indicators?" | about ten documents in reading order, why each, which pages; the two to read in an hour |
| What's new | "What has been added since 1 November?" / "What did ZOE publish in 2025?" | additions grouped by theme, with highlights |
| Source finder | "Where does ZOE say that ...?" + a claim or figure | the document and page, or a clear "not found" / "found, but different" |

Each case is a short text file you can edit in the browser. To add your own, follow `use-cases/_HOW-TO.md`. The skill picks up new and changed cases on its next run, so nobody needs to download it again. People can ask "what can the ZOE library skill do?" to see the list.

The build also fills in a document **type** (news post, policy brief, report, ...) where it can tell from the title, file name or address, so that "what's new" and other filters can group documents.

## Sharing the skill

After the first build, go to **Releases** (right-hand side of the repository page) → **Latest version of the skill**, and download the `.zip` file (the `.skill` file next to it is identical). Share that release link with others. Each person downloads it and uploads it in Claude under **Customize → Skills** (the + button, then "Upload a skill"). Code execution must be turned on in their Claude settings, as for any skill.

People only need to download it again if you change the skill's settings or instructions (`library.yaml` or `skill-template/`), not when you add documents.

## Rights

Everything in a public repository can be downloaded by anyone. This applies to documents collected from websites too, including the text of partner documents (by default only the extracted text is stored, not the files): point the check only at sites whose documents may be republished, and check the licences of partner publications. Only upload full texts you are allowed to share publicly: your own work, open-access and Creative Commons-licensed publications, public reports. For copyrighted books and articles, add a catalog-only entry (no `file:`) with your own summary, or keep the PDF out and describe it.

## What's in this repository

| Path | What it is | Who edits it |
|---|---|---|
| `documents/` | Your uploaded files; `documents/web/` holds the text of documents collected from websites | You, and the weekly website check |
| `catalog.yaml` | Metadata and summaries | You |
| `summaries.yaml` | Automatically drafted summaries (if enabled) | Built automatically; you can correct it |
| `sources-state.json` | What the website check has already seen | Built automatically, don't edit |
| `MANUAL_UPLOADS_NEEDED.md` | Partner documents the check couldn't fetch | Built automatically |
| `documents/manual/` | Documents you upload by hand from that list | You |
| `library.yaml` | Name, topics, settings | You (once) |
| `library/` | Extracted texts and catalog that Claude reads | Built automatically, don't edit |
| `skill-template/` | The skill's instructions and search scripts | Only to change how Claude reports |
| `use-cases/` | Pre-scripted tasks (briefing note, draft check, ...) | You, whenever you like |
| `CATALOG_GAPS.md` | Documents whose catalogue entry is missing or weak | Built automatically |
| `build/` | The build script | Rarely |
| `.github/workflows/` | Runs the build on every change | Rarely |

To build on your own computer instead: `pip install -r build/requirements.txt`, then `python build/build_library.py`. The skill appears in `dist/`.

## Troubleshooting

- **Build fails at "Save the rebuilt library" or "Publish":** check step 4 of the setup (workflow permissions).
- **Claude says it used the bundled snapshot:** GitHub wasn't reachable from that person's Claude, usually because their network settings for code execution block it. The answer is still valid, just possibly missing the newest documents. Allowing github.com in those settings fixes it.
- **The skill doesn't trigger when it should:** add more related terms to `topics` in `library.yaml`. People can also always ask directly: "check the library for anything on X".
- **The .skill file is too large to upload:** set `bundle_fulltext: false` in `library.yaml`.
