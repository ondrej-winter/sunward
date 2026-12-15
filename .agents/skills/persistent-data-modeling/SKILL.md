---
name: persistent-data-modeling
description: Design or review how an application stores durable records. Use when defining record identity, relationships, constraints, ownership, or the behavior of concurrent writes and deletions in a database, document store, or file.
metadata:
  version: "1.0.0"
  last-verified: "2026-12-08T19:45:52Z"
---

# Persistent Data Modeling

Produce a model that explains which states the application accepts, what it may
read or change, and how the store enforces those rules. For a design, give the
record shapes, write rules and a verification plan. For an implementation or
review, compare those rules with the actual write paths and available evidence.

## 1. Start with the records and their uses

Trace the main reads, writes and deletions from their callers to storage. Inspect
existing schemas or formats, constraints, importers, background jobs and fixtures
when available. Use representative synthetic or sanitized records. For an
existing store, include older supported records and the meaning of absent fields.
For a new store, derive the model from the operations and assumptions it must
support.

For each record, identify its stable identity, the scope in which that identity
is unique, the owner allowed to change it, and which fields are authoritative or
derived. Define cardinality and optionality for relationships. Decide what may
happen to dependent records when an owner is removed, including references in
other stores. Document unresolved product choices that would change the allowed
states.

## 2. Specify how each invariant holds

State rules as outcomes a reader can check, such as “each seat has at most one
active reservation for a performance.” For each rule, identify all writers that
can affect it and the mechanism that enforces it. Consider stored constraints,
atomic conditional writes or a single serialized writer, according to the
capabilities of the actual store. An application check followed by a separate
write leaves a race when other writers can bypass or interleave with it.

Group changes that must succeed or fail together. Define what the caller sees
on conflict, interruption or retry. For updates spanning stores, describe any
temporarily inconsistent state the application permits, how readers handle it,
and how the system reconciles it. Check the chosen mechanism against every
supported writer, including imports and maintenance jobs.

Use the required reads to check that the model can answer them at representative
volumes. Where a projection, index or duplicate field supports an access pattern,
record its source and how changes or deletions reach it.

## 3. Exercise the storage rules

For an implementation or runtime verification, use a disposable store with the
relevant engine, configuration and writer behavior. Check final persisted state
after reopening or rereading it independently of the write path. Select cases
that distinguish the proposed guarantees from a model that only passes ordinary
single-writer tests.

| Case | What to verify |
| --- | --- |
| Normal round trip and invalid record | Required values and relationships survive a fresh read. Rejected writes leave the previous state intact. |
| Competing writers | Coordinate independent writers at the point of contention. Check each outcome and the persisted invariant after both finish. |
| Parent deletion | Exercise the chosen restriction, cascade, retention or detach rule with existing children. Inspect both records and references. |
| Interrupted or repeated write | Exercise a relevant failure boundary. Inspect durable state and check that recovery or replay respects the write rule. |
| Existing data | Read a representative supported older record. Check that updates preserve required fields and relationships. |

For example, consider reservations keyed by performance and seat. Start two
independent clients claiming the same seat for different customers. Expect one
accepted reservation and one conflict, then verify the winning reservation from
a fresh reader. If the agreed policy prevents deleting a performance with active
reservations, try the deletion and verify that both the performance and its
reservation remain. These cases test different rules and can fail independently.

## 4. Report what the evidence establishes

Summarize the model, enforcement mechanism and evidence for each material rule.
Identify any existing data or writer that violates the design and what decision
it requires. If the request includes transitioning existing records or consumers,
route that part to `deprecation-and-migration` when available. Carry forward the
old and new record shapes, invariants, affected writers and compatibility needs.

If a representative store, independent writer or safe failure fixture is
unavailable, finish the design or static review using the evidence at hand.
Name the unexercised rule, the missing prerequisite and the experiment that
would establish it. A mock can demonstrate caller behavior. A storage guarantee
requires evidence from the relevant storage system and configuration.
