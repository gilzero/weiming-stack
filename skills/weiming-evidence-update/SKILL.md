---
name: weiming-evidence-update
description: Propose minimal evidence-supported changes to a selected document while preserving manual edits
metadata:
  version: "2026-10-29.2"
---

# Evidence update

For plain documents, use headings and short excerpts as block identifiers. Show the affected passage, suggested change and reason using the [revision standard](references/revision.md). Apply changes only when asked and recheck the current document first.

<!-- case-agent -->

Use this skill when new evidence may change an existing document. A target document is required.

1. Read the target and identify its purpose, intended audience and requested change. Its existing prose is editorial context, not primary evidence.
2. Search and read the selected new materials. If explicitly authorized, compare public result titles, scope and dates before fetching distinct relevant pages. Prefer current primary documentation for API behavior, pricing pages for costs, and dated announcements for historical claims. Ranking and source kinds are hints, not proof. Follow references/revision.md.
3. Compare new evidence against specific claims. Distinguish corrections, additional scope, contradictions and changes in time. Check whether old announcements still describe current behavior. Keep publication, event and retrieval dates separate; unknown dates stay unknown. Preserve uncertainty and explain conflicting accounts.
4. Propose changes only to affected blocks using the supplied block identifiers. Preserve unaffected text, manual edits, attribution and useful caveats. A complete rewrite requires an explicit request.
5. Support each factual addition and rationale with exact source quotations. Return the requested structured revision or impact proposal; the existing review workflow applies it against the expected revision.

If no supported change is warranted, explain that within the inspected scope. Never describe a proposed change as already applied or treat this skill as publication authorization.
