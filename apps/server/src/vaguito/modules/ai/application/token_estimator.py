from vaguito.modules.ai.application.request_validation import (
    RequestValidator,
)
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionConfigurationError,
)
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    TextGenerationRequest,
    TokenEstimate,
)
from vaguito.modules.ai.domain.token_estimation import (
    EstimationProfile,
    EstimationProfileNotFound,
    TokenEstimationBreakdown,
)

type ProfileKey = tuple[str, str, str | None]


class EstimationProfileRegistry:
    def __init__(
        self,
        profiles: tuple[EstimationProfile, ...],
    ) -> None:
        self._profiles: dict[
            ProfileKey,
            EstimationProfile,
        ] = {}

        for profile in profiles:
            key = (
                profile.provider_slug,
                profile.adapter,
                profile.external_id,
            )

            if key in self._profiles:
                raise ExecutionConfigurationError("Duplicate token estimation profile.")

            self._profiles[key] = profile

    def resolve(
        self,
        target: ExecutionTarget,
    ) -> EstimationProfile:
        exact_key = (
            target.provider.slug,
            target.provider.adapter,
            target.model.external_id,
        )

        profile = self._profiles.get(
            exact_key,
        )

        if profile is not None:
            return profile

        provider_key = (
            target.provider.slug,
            target.provider.adapter,
            None,
        )

        profile = self._profiles.get(
            provider_key,
        )

        if profile is None:
            raise EstimationProfileNotFound(
                "No token estimation profile exists for the execution target."
            )

        return profile


class ConservativeTokenEstimator:
    def __init__(
        self,
        *,
        validator: RequestValidator,
        profiles: EstimationProfileRegistry,
    ) -> None:
        self._validator = validator
        self._profiles = profiles

    def breakdown(
        self,
        target: ExecutionTarget,
        request: TextGenerationRequest,
    ) -> TokenEstimationBreakdown:
        metrics = self._validator.validate(
            request,
        )

        profile = self._profiles.resolve(
            target,
        )

        # Conservative local heuristic:
        # reserve one base token per UTF-8 content byte.
        content_tokens = metrics.total_content_bytes

        overhead_tokens = profile.request_overhead_tokens + (
            metrics.message_count * profile.message_overhead_tokens
        )

        if metrics.has_system_instruction:
            overhead_tokens += profile.system_overhead_tokens

        base_input_tokens = content_tokens + overhead_tokens

        # Integer arithmetic avoids floating-point
        # precision loss and rounds upwards.
        adjusted_input_tokens = (base_input_tokens * profile.safety_factor_percent + 99) // 100

        safety_margin_tokens = adjusted_input_tokens - base_input_tokens

        result = TokenEstimationBreakdown(
            metrics=metrics,
            content_tokens=content_tokens,
            overhead_tokens=overhead_tokens,
            safety_margin_tokens=safety_margin_tokens,
            requested_output_tokens=request.max_output_tokens,
            additional_output_tokens=(profile.additional_output_tokens),
        )

        # Validate the complete estimate against the
        # supported economic storage range.
        result.to_estimate()

        return result

    def estimate(
        self,
        target: ExecutionTarget,
        request: TextGenerationRequest,
    ) -> TokenEstimate:
        return self.breakdown(
            target,
            request,
        ).to_estimate()
