# ADR 0018: Dynamic Model Routing

## Status

Accepted for implementation.

## Date

2026-12-16.

## Context

Vaguito has an operational inference gateway,
economic authorization, token estimation,
provider adapters and technical capability
verification.

The execution target is currently selected
explicitly by the caller.

Automatic model selection is required to support
future conversational and autonomous workflows.

The selection process must remain independent
of individual AI providers.

## Decision

Introduce a dedicated routing domain within
the existing AI module.

Separate routing into four components:

1. Routing domain and selection contracts.
2. Candidate discovery and eligibility.
3. Deterministic ranking and selection.
4. Inference gateway integration.

## Routing request

A routing request contains:

- Route purpose.
- Existing text generation request.
- Required technical capabilities.

The initial implementation supports text generation.

Additional required capabilities can be represented
without implying operational support.

## Candidate identity

Each candidate contains:

- Route identifier.
- Provider identifier.
- Model identifier.
- Provider slug.
- External model identifier.
- Configured priority.
- Provider catalog revision.

Candidate identity does not contain credentials,
provider clients or executable callbacks.

## Candidate discovery

Candidate discovery operates against the local
model catalog.

No provider requests are permitted during discovery.

Disabled routes may be represented for diagnostic
purposes.

Candidate discovery must not perform economic
reservations or mutate catalog state.

## Eligibility

Eligibility must account for:

- Route availability.
- Provider availability.
- Model availability.
- Required technical capability evidence.
- Supported operations.
- Registered execution adapter.
- Explicit execution and estimation profiles.
- Request and model token limits.
- Current economic authorization.
- Quota group state.
- Remaining economic quota.

Eligible candidates require a valid token estimate.

Rejected candidates expose stable machine-readable
rejection reasons.

Evaluation must not reserve economic quota.

## Ranking

Ranking must operate exclusively on eligible
candidates.

Selection must be deterministic.

The initial ranking policy will use explicitly
configured priorities and deterministic tie-breaking.

Priority semantics must remain compatible with
the existing route configuration.

Historical latency and token usage are not
initial ranking inputs.

Future ranking policies may incorporate measured
performance after sufficient observations.

No model identifier may be hardcoded.

## Routing decision

The decision contains:

- Evaluation timestamp.
- Candidate assessments.
- Selected route identifier, when available.

A selected route must exist in the assessments
and must be eligible.

An empty selection is valid only when no
eligible candidates exist.

A routing decision is not an execution
authorization.

## Execution boundary

The inference gateway remains responsible for:

- Resolving the execution target.
- Revalidating technical evidence.
- Estimating and validating token usage.
- Economic authorization.
- Economic reservation.
- Atomic dispatch.
- External execution.
- Usage reconciliation.

A routing decision cannot bypass these controls.

Catalog changes between selection and execution
must be handled explicitly during gateway integration.

## Economic safety

Routing must not enable paid execution.

No implicit paid fallback is permitted.

Expired evidence or economic authorization
must prevent model eligibility.

Economic quota observations are advisory until
the transactional execution authorization succeeds.

## Security

Routing contracts must not expose credentials.

Rejection reasons must not contain secrets,
raw provider responses or user content.

Provider-specific validation belongs to the
appropriate execution adapter.

## Testing

Domain contracts are tested without a database,
network access or AI provider credentials.

Candidate discovery and eligibility will receive
integration tests.

Ranking will receive deterministic selection tests.

Gateway integration will validate state changes
between selection and execution.

## Consequences

Benefits:

- Provider-independent model selection.
- Explainable eligibility decisions.
- Explicit economic and technical constraints.
- Separation of selection and authorization.
- Extensible routing architecture.

Trade-offs:

- Additional domain contracts.
- Potentially stale candidate snapshots.
- Additional catalog and policy reads.
- Need for bounded candidate evaluation.

## Deferred work

- Automatic fallback.
- Persistent routing decisions.
- Historical performance ranking.
- Adaptive model selection.
- Routing administration API.
- Non-text execution routing.
- Automatic capability evidence renewal.

## Implementation stages

02.6A: Routing domain and selection contracts.

02.6B: Candidate discovery and eligibility.

02.6C: Ranking and selection engine.

02.6D: Inference gateway integration.

## Candidate discovery implementation

Implemented through SQLAlchemyRoutingCandidateSource.

Discovery performs a single joined query against:

- AIRoute.
- AIModel.
- AIProvider.

Only required identity and routing metadata
columns are retrieved.

Candidates are filtered by route purpose.

Disabled routes, providers and models
remain visible for eligibility diagnostics.

Existing catalog constraints guarantee:

- Unique purpose and priority.
- Unique purpose and model.
- Nonnegative route priority.

Lower numeric priority is evaluated first.

UUID ordering provides deterministic
secondary ordering.

Candidate limits are injected explicitly.

Discovery retrieves at most the configured
limit plus one record.

Limit overflow raises an explicit error.

Silent candidate truncation is prohibited.

Discovery performs no catalog mutations,
economic reservations or provider requests.

Provider catalog revisions do not necessarily
reflect route priority or enabled-state changes.

Route consistency requires independent
validation during eligibility and execution.

## Technical eligibility implementation

Technical eligibility is evaluated separately
from economic eligibility.

Introduced contracts:

- RoutingSnapshot.
- TechnicalAssessment.
- RoutingSnapshotReader.
- TechnicalEligibilityEvaluator.

TechnicalAssessment does not represent
complete execution eligibility.

Snapshot loading uses a bounded joined query
for all requested candidates.

The query retrieves the latest evidence
per model and capability.

Catalog and evidence are read within
a single SQL statement.

Candidate identity is revalidated against:

- Route identifier.
- Route purpose.
- Route model.
- Route priority.
- Provider identifier.
- Provider slug.
- External model identifier.
- Catalog revision.

Disabled routes, providers and models
are rejected explicitly.

Capability evaluation reuses
build_capability_report.

Operator attestations do not constitute
verified technical capabilities.

Text operation support is required.

Explicit adapter preflight is required.

Token estimate validation is shared
with the inference gateway.

Local preparation errors are sanitized.

Prepared execution callbacks are never
invoked during routing.

No economic reservations are created.

No external inference is performed.

Additional capability requirements
do not imply non-text execution support.

Snapshot observations remain advisory.

The inference gateway remains responsible
for final transactional authorization.

## Economic eligibility implementation

Economic eligibility is evaluated after
technical eligibility.

Introduced contracts:

- EconomicSnapshot.
- RoutingEconomicReader.
- EconomicEligibilityEvaluator.

Economic snapshots include current catalog
identity, policy, quota group, consumption
and economic coordination state.

Snapshot retrieval is bounded and grouped.

Shared economic query expressions preserve
the same accounting semantics used by the
transactional economic repository.

Quota consumption uses accounted tokens.

Cancelled reservations are excluded.

Rolling windows:

- 60 seconds for RPM and TPM.
- 24 hours for RPD.

Old dispatched reservations prevent
economic eligibility.

Missing coordination or clock rollback
prevents economic eligibility.

Economic authorization reuses
ensure_policy_allows.

Quota evaluation reuses
ensure_quota_available.

Ordinary inference authorization is required.

Probe-only policies cannot authorize
ordinary model routing.

Technical estimates are preserved.

Technical rejections cannot be removed
during economic evaluation.

CandidateEligibilityService combines
technical and economic assessments.

Eligibility observations do not reserve quota.

No external execution is permitted during
candidate evaluation.

Final authorization remains transactional
and belongs to the inference gateway.

## Ranking and selection implementation

DynamicModelRouter coordinates:

- Candidate discovery.
- Batched candidate eligibility.
- Ranking strategy.
- Routing decision construction.

RankingStrategy is an injectable contract.

PriorityRankingStrategy provides
deterministic initial ordering:

1. Ascending route priority.
2. Ascending route UUID.

Only eligible candidates may be ranked.

Ranking cannot add, remove, duplicate
or modify candidate assessments.

Eligibility assessments must match
the discovered candidate collection.

RoutingDecision preserves all assessments.

Eligible assessments appear in ranked order.

Rejected assessments preserve their
original discovery order.

Empty discovery skips eligibility
and ranking operations.

No eligible candidates produces
a decision without a selected route.

Infrastructure failures are not
converted into empty routing decisions.

RoutingSettings centralizes the
candidate limit.

Default candidate limit: 100.
Supported range: 1 to 256.

The upper bound conservatively limits
SQL parameter usage.

Routing composition shares the configured
limit across all routing repositories.

Selection creates no reservations
and performs no external execution.

Routing decisions remain advisory.

Final execution authorization belongs
to the inference gateway.

## Transactional routing authorization

RoutingAuthorization binds the selected candidate,
purpose, required capabilities and token estimate.

The gateway revalidates the selected target and estimate.

Reservation and dispatch revalidate route identity,
enabled state, priority, purpose and required capabilities.

Existing economic authorization remains mandatory.

Direct execution and technical probes remain compatible.

## Routed inference gateway

RoutedInferenceGateway selects a model and delegates
execution to the transactional inference gateway.

The result includes the routing decision and execution.

No eligible candidate raises NoEligibleModelError.

Selection and execution share the registry and estimator.

Execution failures do not trigger automatic fallback.
