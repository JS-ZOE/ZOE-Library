---
title: What's new
use_when: Someone wants to know what has been added to the library recently, or published in a given period.
triggers:
  - What's new in the ZOE library?
  - What has been added since ...?
  - What did ZOE publish in 2025?
  - Was ist neu in der Bibliothek?
needs:
  - a period, e.g. "since 1 November", "this month", "in 2025" (default: the last 30 days of additions)
---

# What's new

## Steps

1. Turn the period into a date or year range.
   - "Added since" means documents that entered the library in that period: `list_documents.py LIBRARY_DIR --added-since YYYY-MM-DD`.
   - "Published in" means the documents' own publication year: `--year-from` and `--year-to`.
   If it's unclear which the user means, use publication dates for questions about what ZOE published, and dates added for what's new in the library.
2. Note that documents collected when the library was first set up all share the same date added. If that date falls inside the period, say that the results include the initial collection, and offer publication years instead.
3. Read the description of each document listed. Where it is only an opening excerpt, skim the document's first pages to get its gist.
4. Group the documents by theme, such as fiscal policy, industrial policy, wellbeing and beyond GDP, intergenerational fairness, or energy, and within each theme by type: reports and briefs first, then news posts.

## Output

**What's new: [period]** · N documents

**Highlights**: two or three sentences on the most significant additions.

**[Theme]**
- **‘Title’** (type, Year) · added DATE · [link]: one line on what it is about
- ...

**News and commentary**: the news posts in the period, one line each.

If nothing was added in the period, say so and give the date of the most recent addition.
