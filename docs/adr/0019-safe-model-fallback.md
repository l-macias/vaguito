# ADR-0019: Safe Model Fallback

Status: Accepted

## Decision

Fallback requires both a recoverable error
and a confirmed pre-reservation failure
or transactional reservation rollback.

All attempts preserve the original request UUID.

Previously attempted routes and models
cannot be repeated.

Cancelled reservations remain terminal.

Unknown execution outcomes, timeouts,
duplicate executions and reconciliation
failures prohibit automatic fallback.

Generic economic denials remain terminal.

Every alternative requires full transactional
authorization.

## Implementation

- FallbackPolicy.
- FallbackAttempt.
- FallbackDecision.
- ExecutionFailurePhase.
- FallbackFailure.
- Typed error classification.

Gateway integration remains pending.
