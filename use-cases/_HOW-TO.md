# How to write a use case

Each file in this folder (except those starting with `_`) is a pre-scripted task for the library skill. Claude reads the list of use cases whenever the skill runs. When a request matches one, it follows that file instead of its default report.

To add one, click **Add file → Create new file** in this folder and name it, e.g. `consultation-response.md`. Copy the layout below, and commit. The library rebuilds, and the skill picks the new case up the next time it runs; nobody needs to download the skill again. Edit or delete cases the same way.

```markdown
---
title: Short name of the task
use_when: One sentence on the situations it is for.
triggers:
  - A typical request, in the words people would use
  - Another one (German examples help too)
needs:
  - what Claude needs from the user
  - optional inputs, marked as optional
---

# Short name of the task

## Steps

1. What to do first ...
2. ...

## Output

The exact structure of the answer: headings, tables, length.
```

Tips:
- Write the steps as you would brief a capable research assistant: say what to look for, and why.
- Be specific about the output. Claude follows the structure you give.
- Claude has `search_library.py` (full-text search, reading pages) and `list_documents.py` (filter by date added, year, type, language, keyword). You can name them in the steps, but you don't have to.
- The skill's general rules always apply: no invented sources, short quotations, outside knowledge marked as such.
