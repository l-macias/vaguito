from vaguito.modules.ai.domain.routing import CandidateAssessment, RoutingContractError


class PriorityRankingStrategy:
    """Lower configured priority wins; route UUID breaks ties deterministically."""

    def rank(self, assessments: tuple[CandidateAssessment, ...]) -> tuple[CandidateAssessment, ...]:
        if any(not item.eligible for item in assessments):
            raise RoutingContractError("Ranking requires eligible assessments only.")
        if len({item.candidate.route_id for item in assessments}) != len(assessments):
            raise RoutingContractError("Duplicate ranking route identifiers.")
        return tuple(
            sorted(
                assessments, key=lambda item: (item.candidate.priority, item.candidate.route_id.int)
            )
        )
