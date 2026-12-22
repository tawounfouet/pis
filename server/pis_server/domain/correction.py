"""Calcul de la révision suivante quand une autre valeur est retenue."""

from dataclasses import dataclass
from uuid import UUID

from pis_server.domain.temporal import Occurrence

COUNTER_MAX = 2**53 - 1  # plus grand entier exact pour un navigateur


class Rejected(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class Claim:
    assertion_id: UUID
    event_id: UUID
    predicate: str
    value: Occurrence


def plan_correction(
    current: Claim, candidate: Claim, chosen: UUID, base: int, expected: int, limit: int = COUNTER_MAX
) -> int:
    """Renvoie le numéro de la révision suivante, ou lève Rejected."""
    if base != expected:
        raise Rejected("STALE_REVISION")
    if (
        current.event_id != candidate.event_id
        or current.predicate != "occurrence"
        or candidate.predicate != "occurrence"
        or current.assertion_id == candidate.assertion_id
        or chosen != candidate.assertion_id
    ):
        raise Rejected("INVALID_SELECTION")
    if current.value == candidate.value:
        raise Rejected("NO_VALUE_CHANGE")
    if base >= limit:
        raise Rejected("REVISION_LIMIT")
    return base + 1
