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
