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

## Execution failure phase reporting

InferenceGateway exposes generate_selected_text_observed.

SelectedExecutionFailure reports the observed phase,
candidate identity, request UUID and classified reason.

Unknown reservation outcomes remain terminal.

Confirmed cancellation remains terminal.

Task cancellation propagates normally.

Existing execution methods remain compatible.

Recoverable reservation errors require confirmed
transactional rollback.

## Fallback orchestration

FallbackEngine consumes a single routing decision.

Only eligible, previously unattempted models
can participate in fallback.

Observed failures must match the attempted
candidate and original request UUID.

FallbackPolicy determines continuation.

Unobserved failures and cancellation propagate.

Successful execution requires result validation.

Initial routing decision and attempt history
are preserved.

Operational composition remains pending.

## Operational fallback integration

Fallback composition integrates the router,
observed execution gateway and fallback policy.

VAGUITO_AI_FALLBACK_MAX_ATTEMPTS controls
the total attempt limit.

Default: 3.
Supported range: 1 to 256.

Existing gateway factories remain compatible.

Integration tests verify ledger consistency,
safe recovery and terminal failure handling.
