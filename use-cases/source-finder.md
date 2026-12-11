---
title: Source finder
use_when: Someone has a claim, figure or quotation and wants to know which document in the library it comes from, or whether the library backs it at all.
triggers:
  - Where does ZOE say that ...?
  - Find the source for this claim
  - Which document has the figure ...?
  - Is this really in a ZOE publication?
needs:
  - the claim, figure or quotation (one or several)
---

# Source finder

## Steps

1. For each claim, pick out its most distinctive parts: numbers, named policies, unusual phrases and proper names. These find a source faster than general terms.
2. Search for the distinctive parts first. For a figure, search the number in its likely forms, for example `561`, `561 billion`, `561 Mrd`. Then search the claim's key concepts, in English and German.
3. Open every promising hit and compare the passage with the claim word by word: same figure, same unit, same year, same scope, same direction.
4. Give a verdict for each claim:
   - **Found**: the document says this, with the page
   - **Found, but different**: a similar statement exists but the figure, scope, date or wording differs in a way that matters; say exactly how
   - **Not found**: no document in the library says this. Mention the closest passage if there is one.
5. Never present a near-match as a match. If the user's wording overstates the source, say so.

## Output

**Source finder**

For each claim:

**Claim**: "…" (as given)
**Verdict**: Found / Found, but different / Not found
**Source**: Author (Year), ‘Title’, PDF p. N · [link]
**The document says**: short quotation (one or two sentences) or close paraphrase
**Note**: any difference in figure, scope, date or wording, or which document is the original if several repeat the claim

When several documents repeat the same claim, name the earliest or most authoritative one as the source and list the others.
