---
title: Reading list
use_when: Someone wants to get into a topic and asks which documents in the library to read, and in what order.
triggers:
  - What should I read on ...?
  - Give me a reading list on ...
  - Which ZOE documents are essential for ...?
  - Leseliste zu ...
needs:
  - the topic
  - optionally how many documents (default 10) and how much time the reader has
---

# Reading list

## Steps

1. Search broadly as in the main skill: the catalogue, then full-text searches with synonyms and German terms. Also run `list_documents.py LIBRARY_DIR --keyword "<core term>" --sort year` to catch documents whose summaries name the topic.
2. Open each candidate to check it really is about the topic, not just mentioning it, and to judge its length and depth from the page count.
3. Rank by usefulness for someone getting into the topic:
   - an accessible overview or policy brief first
   - then the core reports and analyses
   - then specialised or technical pieces
   - then older documents worth reading for background or to see how the thinking developed
   Prefer the most recent version where several documents cover the same ground, and mention the alternatives.
4. Skip near-duplicates such as press releases and media briefs for a report that is already listed, unless they are the shortest way in.

## Output

**Reading list: [topic]** · N documents, ordered for reading

1. **‘Title’** (Author, Year) · type, about N pages · [link]
   Why read it: one line. Start with: the section or pages that matter most (PDF p. ...).
2. ...

**If you only have an hour**: the two documents to read, and which pages.

**Also in the library**: a line naming further relevant documents that didn't make the list.

If the library has fewer than five genuinely relevant documents, list only those and say the topic is thinly covered.
