# ZOE Institute library for Claude

This repository holds a searchable library of the **ZOE Institute for Future-fit Economies'** publications and news posts in English and German, plus a **Claude skill** that uses it.

With the skill added, you can ask Claude things like *"What has ZOE said about the EU fiscal rules?"* Claude then searches the whole library and tells you which documents are relevant, with page references and links to the originals. If nothing in the library covers your question, it says so.

The library updates itself every week from the ZOE website, so you never need to download documents yourself.

**Jump to:** [Use the skill](#use-the-skill) · [What you can ask](#what-you-can-ask) · [Look after the library](#look-after-the-library) · [Questions and problems](#questions-and-problems) · [Reference](#reference)

---

## Use the skill

You need a Claude account. It takes about two minutes.

1. **Download the skill.** Open the [latest release](../../releases/latest) and download **`zoe-library.zip`**. Don't unzip it.
2. **Turn on code execution in Claude.** Go to **Settings → Capabilities** and switch on **Code execution and file creation** (in newer versions it's called **Create and edit files**). Skills need it. The skill also has to reach GitHub, where the library lives: if that page has a network access or allowed-domains setting, allow `github.com`.
3. **Add the skill.** Go to **Customize → Skills**, click **+**, then **Create skill → Upload a skill**, and choose the file you downloaded.

**Or let Claude fetch it for you.** In a Claude chat, paste:

> Download `zoe-library.zip` from the latest release of https://github.com/JS-ZOE/ZOE-Library and give it to me as a skill file I can save.

Claude hands you the file. Depending on your app, its card may have a button to save it as a skill straight away; otherwise download it and do step 3. This needs code execution (step 2) and a network setting that lets Claude reach GitHub. If Claude can't reach GitHub, use steps 1 to 3. Make sure it uses the release file: a skill Claude builds from the repository's folders won't work.

That's it. Ask a question about a topic ZOE works on, or say "check the ZOE library for…". To check it's working, ask: *"What can the ZOE library skill do?"*

**Do I need to download it again when new documents arrive?** No. The skill fetches the latest library each time it runs. You only need a new download when the skill's own instructions change, which the release notes say.

**What does the skill send where?** Nothing. It downloads the public texts in this repository and reads them inside your Claude session. It needs to reach GitHub to do that: if it can't, it tells you so rather than answering from an older copy.

---

## What you can ask

**Any question about ZOE's work**, for example *"What does the library say about green investment and the EU budget?"* You get:
- the relevant documents, most relevant first, each with what it says and the page numbers
- a short synthesis across them
- where documents disagree, and what the library doesn't cover

**Ready-made tasks.** These follow a fixed recipe and format:

| Task | Ask, for example | You get |
|---|---|---|
| **Position check** | "What is ZOE's position on the EU fiscal rules?" | where ZOE stands now, a dated timeline of how its position developed, the core arguments |
| **Draft check** | "Check my draft against the ZOE library", plus your text or file | each claim rated *supported / partly supported / contradicted / not covered*, what to fix, what to cite |
| **Briefing note** | "Write a one-page briefing on industrial policy for a meeting with the ministry" | key messages, findings, recommendations and gaps, all with references |
| **Reading list** | "What should I read on beyond-GDP indicators?" | about ten documents in reading order, with the pages that matter, and the two to read if you only have an hour |
| **What's new** | "What's been added since 1 November?" or "What did ZOE publish in 2025?" | new documents grouped by theme |
| **Source finder** | "Where does ZOE say that…?", plus a claim or figure | the document and page, or a clear *found, but different* or *not found* |

You can ask in English or German.

**Good to know:**
- Page numbers are positions in the PDF file, which can differ from the numbers printed on the pages.
- Search matches words, not meanings. Claude adds synonyms and translations, but if you think something is missing, try rephrasing.
- The skill only knows what's in this library. When Claude adds anything from elsewhere, it says so.

---

## Look after the library

This part is for whoever maintains the repository. Everything happens in the browser on github.com, and you never need to install anything.

<details>
<summary><b>New to GitHub? Five words you'll meet</b></summary>

- **Repository**: this project, meaning all its files and folders.
- **Commit**: saving a change. After uploading or editing a file, click **Commit changes**.
- **Actions**: the tab where the automatic weekly update runs. A green ✓ means it went fine, a red ✗ means something needs a look.
- **Release**: the downloadable skill file, on the right-hand side of the main page under **Releases**.
- **Upload files**: in any folder, click **Add file → Upload files**, drag files in, then commit. A file with the same name replaces the old one.
</details>

### What happens by itself

Every **Monday morning**, the update:
- checks ZOE's English and German publication pages and the English news page
- downloads anything new, including documents ZOE links on partner websites
- runs text recognition on scanned PDFs
- rebuilds the library and the skill

It also rebuilds within a few minutes whenever you change a file. You can start it by hand under **Actions → Update library → Run workflow**.

### Common tasks

| I want to… | Do this |
|---|---|
| **Add a document myself** | Upload it to the [`documents`](documents) folder (PDF, Word, Markdown or text). It's in the library a few minutes later. |
| **Deal with a red ✗ or an email from GitHub** | Usually a partner website blocked a download. The library was still updated. Open [`MANUAL_UPLOADS_NEEDED.md`](MANUAL_UPLOADS_NEEDED.md) and follow it: download the document in your browser, rename it as shown, and upload it to `documents`. |
| **Improve summaries, authors or years** | In a Claude chat with the skill, say *"Fill the next catalogue batch for the ZOE Institute library."* Claude gives you an updated `summaries-all.yaml` with the new entries added at the end. Upload it to the top level of the repository, where it replaces the old one. [`CATALOG_GAPS.md`](CATALOG_GAPS.md) shows what's still missing. |
| **Correct one document's details by hand** | Add an entry to [`catalog.yaml`](catalog.yaml); the file explains the format. Your entries always win over automatic ones. |
| **Change or add a ready-made task** | Edit a file in [`use-cases`](use-cases), or add one following [`use-cases/_HOW-TO.md`](use-cases/_HOW-TO.md). The skill picks up changes on its next run. |
| **Change the house style** | Edit [`skill-template/style-guide.md`](skill-template/style-guide.md): the language, citation, colour, font and layout rules the skill applies to every answer, document and presentation. It's condensed from ZOE's writing guide and visual styleguide. Like the use cases, changes apply without re-uploading the skill. |
| **Check other websites, or fewer** | Edit the `sources` section in [`library.yaml`](library.yaml); the comments explain each option. |
| **Share the skill** | Send people the link to the [latest release](../../releases/latest) and point them to [Use the skill](#use-the-skill). |

### How documents are described

Claude first reads a catalogue of all documents to choose which ones to open, so good descriptions help. For each document it uses the first of these that exists:

1. your entry in `catalog.yaml`
2. a summary written by Claude in a catalogue batch (all kept in one file, `summaries-all.yaml`)
3. an automatic excerpt from the document's own summary, introduction or opening

Authors, years and document types (report, policy brief, news post, …) are also filled in automatically where the document makes them clear.

---

## Questions and problems

<details>
<summary><b>Claude doesn't use the skill when I expect it to</b></summary>

Ask directly: "check the ZOE library for…". Also make sure the skill is switched on under **Customize → Skills** and code execution is on. If it regularly misses a topic, mention that topic in `skill_description` in `library.yaml`. It's limited to 200 characters, so swap out a less important word.
</details>

<details>
<summary><b>Claude says the library couldn't be reached</b></summary>

The skill keeps no copy of the library, so it only answers from the current version on GitHub. If that Claude account can't reach GitHub, the skill says so instead of answering. That is usually down to the network settings for code execution: under **Settings → Capabilities**, allow network access or add `github.com` to the allowed domains. On Team and Enterprise plans an admin may have to do this.
</details>

<details>
<summary><b>The weekly run shows "New documents: 0" every time</b></summary>

That's normal when ZOE hasn't published anything new. If documents you know exist are missing, the website's layout may have changed. Check the run's summary, and the `sources` settings in `library.yaml`.
</details>

<details>
<summary><b>A run failed at "Save changes" or "Publish"</b></summary>

Go to **Settings → Actions → General → Workflow permissions**, choose **Read and write permissions**, save, and run it again.
</details>

<details>
<summary><b>Scheduled runs stopped</b></summary>

GitHub pauses scheduled runs in repositories with no activity for 60 days and sends an email. Re-enable the workflow in the **Actions** tab.
</details>

<details>
<summary><b>The skill file won't upload to Claude</b></summary>

Make sure you're uploading the `.zip` from the release without unzipping it. The skill holds only its instructions and scripts (the library itself is read from GitHub), so it stays far below claude.ai's limits.
</details>

### Rights

This repository is public, so anyone can download its contents. From website PDFs it stores only the extracted text, with a link back to the original, but that is still a re-publication. Only add documents you're allowed to share publicly: ZOE's own publications (check their licence), openly licensed material, or your own work. Never upload journal articles from publishers. That's why `doi.org` links are skipped automatically.

---

## Reference

<details>
<summary><b>What's in this repository</b></summary>

| Path | What it is | Who changes it |
|---|---|---|
| `documents/` | Documents you add; `documents/web/` holds the text of documents collected from websites | You, and the weekly update (leave `web/` alone) |
| `catalog.yaml` | Your own descriptions of documents | You |
| `summaries-all.yaml` | Summaries written by Claude in catalogue batches, one file that grows with each batch. Don't delete it: the summaries live only here. | You upload the updated version; you can edit it |
| `library.yaml` | Name, topics, websites to check, settings | You, occasionally |
| `use-cases/` | Ready-made tasks (briefing note, draft check, …) | You, whenever you like |
| `library/` | The searchable library the skill reads | Built automatically, don't edit |
| `CATALOG_GAPS.md` | Documents whose description is missing or weak | Built automatically |
| `MANUAL_UPLOADS_NEEDED.md` | Partner documents the update couldn't fetch | Built automatically |
| `sources-state.json` | What the weekly update has already seen | Built automatically, don't edit |
| `skill-template/` | The skill's instructions and search scripts | Only to change how the skill works |
| `build/` | The scripts that collect documents and build the library | Rarely |
| `.github/workflows/` | The schedule and steps of the automatic update | Rarely |
</details>

<details>
<summary><b>Settings in <code>library.yaml</code></b></summary>

| Setting | What it does |
|---|---|
| `skill_name`, `library_name`, `about` | The skill's identifier, the name people see, and a short description |
| `skill_description` | What Claude reads when deciding whether to use the skill: at most 200 characters (a claude.ai limit), so name the main topics and typical requests |
| `topics` | The full list of subjects the library covers. Claude reads it once the skill is in use. |
| `languages`, `ocr_languages` | Languages of the documents, for search terms and text recognition |
| `sources` | Websites to check weekly. Per website: `url` (the list page), `max_depth` (how many clicks deep), `follow` (which links to open), `include` (which PDFs to keep), `pages` (pages to save as text, like news posts), `partner_documents` (also fetch documents linked on partner sites), `pages_if_no_pdf` (keep a summary page when no document is found), `exclude`, `max_pages` |
| `partner_skip` | Partner links never to fetch, e.g. `doi.org` |
| `keep_website_pdfs` | `false` stores only extracted text (default); `true` also stores the PDF files |
| `keep_uploaded_pdfs` | `false` turns PDFs you upload by hand into text files and removes the PDF (default); `true` keeps them |
| `request_delay_seconds` | Pause between requests to a website, to be polite |
| `summary_model` | Only used if an Anthropic API key is set (optional; see below) |
</details>

<details>
<summary><b>Optional: automatic summaries with an API key</b></summary>

Catalogue batches in chat cost nothing extra. If you'd rather have every new document summarised automatically, create an API key at console.anthropic.com (paid per use, a fraction of a cent per document). Then go to **Settings → Secrets and variables → Actions → New repository secret**, name it `ANTHROPIC_API_KEY`, and paste the key. Drafts go to `summaries.yaml`.
</details>

<details>
<summary><b>For technical users: how it works, and running it locally</b></summary>

- `build/fetch_sources.py` crawls the configured pages. It respects robots.txt and waits between requests. It only opens pages it hasn't seen before and records what it has seen in `sources-state.json`. It follows partner links from pages without their own PDF, extracts text page by page, and runs OCR (Tesseract) on scans. Failures are listed in `MANUAL_UPLOADS_NEEDED.md` and fail the run once, to send an email.
- `build/build_library.py` merges the metadata from `catalog.yaml`, the `summaries*.yaml` files, the crawl state and automatic extraction. It writes `library/` (`INDEX.md`, `catalog.json`, `texts/*.md` with `=== page N ===` markers, `CATALOG_GAPS.json`, `use-cases/`) and packages the skill in `dist/`.
- The skill does a sparse, blob-less `git clone` of `library/` only, so it never downloads the documents themselves. It keeps no copy of its own: each time, it checks the repository's latest commit, reuses a copy fetched earlier in the session only if nothing has changed, and reports the library as unavailable (instead of answering) if GitHub can't be reached. Its scripts are `search_library.py`, `list_documents.py`, `catalog_batch.py` and `get_library.py`.

To run it locally: `pip install -r build/requirements.txt` (plus `tesseract-ocr` and `poppler-utils` for OCR), then `python build/fetch_sources.py` and `python build/build_library.py`.
</details>

<details>
<summary><b>Setting up a library like this for other documents</b></summary>

Copy this repository, empty the `documents`, `library` and `use-cases` folders as needed, and delete `sources-state.json`, `CATALOG_GAPS.md`, `MANUAL_UPLOADS_NEEDED.md` and any `summaries*.yaml` files. Then edit `library.yaml`: name, topics and websites, or `sources: []` if you'll only upload documents yourself. Finally, set **Settings → Actions → General → Workflow permissions** to **Read and write** and run the workflow. Files starting with a dot, like `.github`, can't be uploaded through the browser: create them with **Add file → Create new file** and paste in their contents.
</details>
