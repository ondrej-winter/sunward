---
name: write-adr
description: Create or supersede an Architecture Decision Record (ADR), or reconcile an ADR index with existing records. Use the project's numbering, status, and link conventions.
metadata:
  version: "1.4.0"
  last-verified: "2026-12-24T13:11:02Z"
---

# Write an Architecture Decision Record (ADR)

Use this skill to document an architectural decision, record a design choice,
or maintain the index of existing decisions.

When available, use `documentation-and-adrs` to resolve an unclear documentation
need and `update-project-docs` for requested reader-facing updates. Flag any
affected documentation outside the assignment in the handoff.

## Goal

For a new decision, create an ADR with the next sequential number, a clear
title, and a concise record of the decision and its consequences.

For an index-only request, locate the records in step 1 and go to steps 6–7.
Preserve their numbers, dates and statuses. Report duplicate numbers or
conflicting records for resolution. For a review, return findings without
writing files.

## Steps

### 1. Locate the ADR directory

Use the repository's existing ADR directory when one is present. Common names
include `adr/` and `docs/adr/`.

For an index or review, report missing records and request their location if
needed. For a new decision, create an ADR directory only when the user provides
a location or the repository has a clear convention. Ask if the choice remains
unclear.

If other writers can update the records or index, coordinate writes across
worktrees and branches through the project's shared lock, integration queue
or one designated writer. Reread the records and index inside that boundary
and retain it through the last update, including for index-only repairs.
Without coordination, prepare the text or proposed corrections and defer
numbering and index changes.

### 2. Determine the next ADR number

A lock on one slugged filename cannot reserve the shared numeric prefix.

Inspect Markdown files in the ADR directory, identify the existing numeric prefix
width and file-name separator, find the highest prefix, then increment it by one
while preserving that convention.

- If no ADRs exist yet, start with `0001` and use a hyphen after the number.
- Example: if `0003-...` is the latest ADR, use `0004`.
- Ignore files that do not follow the directory's numeric ADR naming convention.

### 3. Create the ADR file

Use the repository's existing ADR file-name convention. If no convention exists,
use this format:

`<adr_directory>/<NNNN>-<short-title-kebab-case>.md`

Example:

`<adr_directory>/0004-standardize-api-error-format.md`

Derive the slug from the ADR title by converting it to kebab-case. Remove filler
words only when doing so keeps the title recognizable.

Check the prefix against all filenames, including different slugs, and create
the new file without overwriting an existing ADR. Keep any shared writer
coordination through the predecessor and index updates below. On retry, inspect
the decision, related records and index first. Reconcile a partially written
decision under its allocated number.

### 4. Fill in the ADR template

If the repository already has an ADR template or consistent ADR format, follow
that local style and adapt the fields below rather than replacing it.

Use today's date for the Date field unless the user requests a different date.

```markdown
# <NNNN>. <Short Title in Title Case>

Date: <YYYY-MM-DD>
Status: Proposed | Accepted | Deprecated | Superseded by [NNNN](./<NNNN>-<slug>.md)

## Context

Describe the situation, constraints, and trade-offs that make this decision
necessary.

## Decision

State the decision clearly in one or two sentences. Prefer active voice, for
example: "We will use X because Y."

## Consequences

List the consequences. Use subsections such as Positive, Negative, and Neutral
when helpful. For simple decisions, a flat list is fine.

- ...

## Alternatives considered

Include this section when meaningful alternatives were evaluated. Omit it when
the decision follows an obvious convention or has no real alternatives.

| Option | Reason rejected |
| ------ | --------------- |
| ...    | ...             |
```

### 5. Set the status

Choose the status that matches the user's intent:

| Status                                     | Use when                                                  |
| ------------------------------------------ | --------------------------------------------------------- |
| `Proposed`                                 | The decision is still under discussion.                   |
| `Accepted`                                 | The decision has been agreed and is in effect.            |
| `Deprecated`                               | The decision was once accepted but is no longer followed. |
| `Superseded by [NNNN](./<NNNN>-<slug>.md)` | A newer ADR replaces it.                                  |

If the user does not specify a status, default to `Proposed`. Use `Accepted`
only when the user clearly indicates that the decision is already in effect.

When recording a replacement, name and link the predecessor. While the
replacement is proposed, retain the predecessor's current status. When the
replacement is accepted and takes effect, update the predecessor's status to
`Superseded by` with a relative link to the successor. Retain the historical
decision and its consequences. Use the project's equivalent status names and
link conventions where present.

### 6. Update or create the ADR index

Locate the canonical index, including any index maintained outside the ADR
directory. Update a hand-authored index in place. For a generated index, use
its documented inputs and generator within the task's authorization.

Match entries to records by number and destination before adding a row. For
an index repair, compare the requested set with the records, add missing
entries and correct stale metadata or links. Flag orphaned entries whose
history is unclear.

Resolve every link from the index's directory. For example, an index at
`docs/README.md` links to `decisions/0004-example.md` for a decision stored
under `docs/decisions/`. The table examples below assume a colocated index.

- If it already contains an ADR table, append an entry such as:

```markdown
| [<NNNN>](./<NNNN>-<slug>.md) | <Short Title> | <Date> | <Status> |
```

- If an index file uses another navigation format, add the entry in that format
  rather than creating a competing table. Preserve hand-authored context.
- For a replacement, reconcile the successor and predecessor entries with the
  statuses in their records and update any supersession links the index uses.
- When creating the first index, list every existing decision in the chosen
  sequence, including the new one. Read its title, date and status from the
  record. Preserve unknown values. For example:

```markdown
# Architecture Decision Records

| ADR                          | Title         | Date   | Status   |
| ---------------------------- | ------------- | ------ | -------- |
| [<NNNN>](./<NNNN>-<slug>.md) | <Short Title> | <Date> | <Status> |
```

### 7. Review and hand off

Before finishing, review the ADR and any index update for:

- a unique number across all slugs, with one matching index entry
- a clear decision statement
- consequences that describe meaningful trade-offs
- valid relative links to related ADRs, issues, or supporting documents
- agreement between both records and index entries for a replacement
- consistency with the repository's existing ADR style

Report the affected records or index, their status, any documentation updates
and unresolved discrepancies.

## Good ADR practices

- Focus on why and what was decided, not step-by-step implementation details.
- Keep the context factual and specific.
- Record one decision per ADR.
- Keep the decision statement short and explicit.
- Link related ADRs, issues, or PRs when helpful.
- Preserve existing ADR style when the repository already has a clear template.
- Do not delete old ADRs; deprecate or supersede them.
