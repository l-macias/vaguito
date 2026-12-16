# ADR-0020: Conversation Engine

Status: Accepted

## Decision

Conversation is an independent domain module.

Messages are immutable and sequentially ordered.

Assistant messages reference their execution UUID.

System instructions belong to the conversation.

Conversation mutations increment the revision.

Archived conversations reject new mutations.

Persistence must enforce atomic revision checks,
unique identities and consistent paginated reads.

Conversation domain does not depend on AI providers.

## Persistence schema

Conversations and messages use separate tables.

Messages enforce unique conversation sequences
and execution identifiers.

Persistence normalizes timestamps to UTC.

Execution identifiers are opaque references.

Repositories enforce atomic transitions and
optimistic concurrency in the next increment.

## Transactional conversation repository

Conversation writes use optimistic concurrency.

Message insertion and revision updates are atomic.

Duplicate identities cause a complete rollback.

Pagination uses exclusive sequence cursors
and a single revision-checked SQL statement.

Maximum page size is explicitly configurable.

Archived conversations remain readable.

## Context window selection

Context selection uses explicit content limits.

System instructions and the latest user message
must always fit within the configured bounds.

Historical turns are included as complete pairs,
prioritizing the most recent contiguous suffix.

Repository reads are bounded and revision-checked.

UTF-8 byte limits do not replace token estimation.

Original messages remain persisted.
