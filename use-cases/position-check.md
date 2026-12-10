---
title: Position check
use_when: Someone wants to know what the library's authors have said on an issue, and how their position has developed over time.
triggers:
  - What is ZOE's position on ...?
  - What has ZOE said about ...?
  - How has ZOE's thinking on ... changed?
  - Wie positioniert sich ZOE zu ...?
needs:
  - the issue (a policy, concept or debate)
  - optionally a time span
---

# Position check

## Steps

1. Pin down the issue in one sentence. If it's broad ("climate"), ask one short question to narrow it, or pick the most likely reading and say which one you took.
2. Search as in the main skill: the catalogue, then two or three full-text searches with synonyms and German terms. Also run `list_documents.py LIBRARY_DIR --keyword "<core term>" --sort year --brief` to see the issue's spread over the years.
3. Read the relevant passages of every document that takes a stance. Separate:
   - **positions**: what the document argues or recommends
   - **descriptions**: what it reports others think, or summarises as background
   Only positions count here.
4. Order the positions by publication year. Look for continuity, shifts, sharpening and reversals, and note what prompted a change when the documents say so (a new EU proposal, a crisis, a new dataset).
5. Check for internal tensions: documents of the same period that pull in different directions, or recommendations that conflict.

## Output

**Position check: [issue]**

**In short**: three to four sentences on where the library's authors stand now and how firmly.

**How the position developed**: a dated timeline, oldest first, one line per step:
- **2021** · *Title* (PDF p. 4): what it argued
- **2023** · *Title* (PDF p. 12): what changed or was added

**Core arguments**: the two to four arguments that recur across documents, each with references.

**Tensions and open questions**: disagreements between documents, and aspects of the issue the library doesn't address.

*Based on N documents, YEAR to YEAR.*

If the library has no position on the issue, say so plainly, and mention the nearest related position if there is one.
