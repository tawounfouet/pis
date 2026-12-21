"""Décisions sur valeurs de confiance du profil E1. Aucun accès externe."""
from dataclasses import dataclass
from datetime import date
from typing import Literal, NewType, assert_never

EventId = NewType("EventId", int)
AssertionId = NewType("AssertionId", int)
PrincipalId = NewType("PrincipalId", int)
SpaceId = NewType("SpaceId", int)
MAX = 2**63 - 1

@dataclass(frozen=True)
class Month:
    year: int
    month: int

    def __post_init__(self) -> None:
        date(self.year, self.month, 1)

@dataclass(frozen=True)
class Unknown:
    pass

Value = date | Month | Unknown
Action = Literal["read", "write"]

def match_day(value: Value, query: date) -> str:
    if isinstance(value, date):
        return "EXACT" if value == query else "OUTSIDE"
    if isinstance(value, Month):
        return "POSSIBLE" if (value.year, value.month) == (query.year, query.month) else "OUTSIDE"
    if isinstance(value, Unknown):
        return "UNKNOWN"
    assert_never(value)

@dataclass(frozen=True)
class Claim:
    event: EventId
    predicate: Literal["occurrence", "issued_at"]
    value: Value

def compare_assertions(a: Claim, b: Claim) -> str:
    if (a.event, a.predicate) != (b.event, b.predicate):
        return "DISTINCT"
    x, y = a.value, b.value
    if isinstance(x, Unknown) or isinstance(y, Unknown):
        return "INDETERMINATE"
    if isinstance(x, date):
        if isinstance(y, date):
            return "EQUAL" if x == y else "CONFLICT"
        if isinstance(y, Month):
            return "COMPATIBLE" if (x.year, x.month) == (y.year, y.month) else "CONFLICT"
        assert_never(y)
    if isinstance(x, Month):
        if isinstance(y, date):
            return "COMPATIBLE" if (y.year, y.month) == (x.year, x.month) else "CONFLICT"
        if isinstance(y, Month):
            return "EQUAL" if x == y else "CONFLICT"
        assert_never(y)
    assert_never(x)

@dataclass(frozen=True)
class Scope:
    actor: PrincipalId
    space: SpaceId
    event: EventId
    action: Action

@dataclass(frozen=True)
class Access:
    request: Scope
    grant: Scope
    target_space: SpaceId
    active: bool
    session: bool
    account: bool
    binding: bool
    owner: bool
    opened: bool
    eligible: bool
    confirmed: bool
    personal: bool
    personal_grant: bool
    start: int
    end: int
    at: int

def authorize(f: Access) -> str:
    if f.end <= f.start:
        return "INVALID_WINDOW"
    allowed = all((f.request == f.grant, f.request.space == f.target_space,
                   f.start <= f.at < f.end, f.active, f.session, f.account,
                   f.binding, f.owner, f.opened, f.eligible, f.personal,
                   f.personal_grant, f.request.action == "read" or f.confirmed))
    return "ALLOW" if allowed else "DENY"

@dataclass(frozen=True)
class Selection:
    before: Claim
    after: Claim
    old: AssertionId
    proposed: AssertionId
    chosen: AssertionId
    base: int
    expected: int
    accept_candidate: bool
    source_review: bool

    def __post_init__(self) -> None:
        for n in (self.base, self.expected):
            if type(n) is not int or not 1 <= n <= MAX:
                raise ValueError("INVALID_REVISION")

def plan_correction(s: Selection) -> int | str:
    if s.base != s.expected:
        return "STALE_REVISION"
    if not (s.before.event == s.after.event
            and s.before.predicate == s.after.predicate == "occurrence"
            and s.old != s.proposed == s.chosen
            and s.accept_candidate and s.source_review):
        return "INVALID_SELECTION"
    if s.before.value == s.after.value:
        return "NO_VALUE_CHANGE"
    return "REVISION_LIMIT" if s.base == MAX else s.base + 1
