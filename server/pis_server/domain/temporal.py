"""Dates telles que la personne les connaît : jour, mois, année ou inconnue."""

import re
from calendar import monthrange
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class InvalidTemporal(ValueError):
    pass


def _whole(value: object, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise InvalidTemporal("nombre hors limites")
    return value


@dataclass(frozen=True, slots=True)
class Day:
    day: date


@dataclass(frozen=True, slots=True)
class Month:
    year: int
    month: int

    def __post_init__(self) -> None:
        _whole(self.year, 1, 9999)
        _whole(self.month, 1, 12)


@dataclass(frozen=True, slots=True)
class Year:
    year: int

    def __post_init__(self) -> None:
        _whole(self.year, 1, 9999)


@dataclass(frozen=True, slots=True)
class Unknown:
    pass


type Occurrence = Day | Month | Year | Unknown


class Match(StrEnum):
    EXACT = "EXACT"
    POSSIBLE = "POSSIBLE"
    OUTSIDE = "OUTSIDE"
    UNKNOWN = "UNKNOWN"


def bounds(value: Occurrence) -> tuple[date, date] | None:
    """Premier et dernier jour possibles, ou None si la date est inconnue."""
    match value:
        case Day(day):
            return day, day
        case Month(year, month):
            return date(year, month, 1), date(year, month, monthrange(year, month)[1])
        case Year(year):
            return date(year, 1, 1), date(year, 12, 31)
        case Unknown():
            return None


def match_day(value: Occurrence, query: date) -> Match:
    span = bounds(value)
    if span is None:
        return Match.UNKNOWN
    if not span[0] <= query <= span[1]:
        return Match.OUTSIDE
    return Match.EXACT if isinstance(value, Day) else Match.POSSIBLE


def parse(raw: object) -> Occurrence:
    if not isinstance(raw, Mapping):
        raise InvalidTemporal("objet attendu")
    match dict(raw):
        case {"kind": "DAY", "date": str(text), **rest} if not rest:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
                raise InvalidTemporal("jour mal formé")
            try:
                return Day(date.fromisoformat(text))
            except ValueError as error:
                raise InvalidTemporal("jour inexistant") from error
        case {"kind": "MONTH", "year": year, "month": month, **rest} if not rest:
            return Month(year, month)
        case {"kind": "YEAR", "year": year, **rest} if not rest:
            return Year(year)
        case {"kind": "UNKNOWN", **rest} if not rest:
            return Unknown()
    raise InvalidTemporal("forme inconnue")


def dump(value: Occurrence) -> dict[str, str | int]:
    match value:
        case Day(day):
            return {"kind": "DAY", "date": day.isoformat()}
        case Month(year, month):
            return {"kind": "MONTH", "year": year, "month": month}
        case Year(year):
            return {"kind": "YEAR", "year": year}
        case Unknown():
            return {"kind": "UNKNOWN"}


@dataclass(frozen=True, slots=True)
class Period:
    """Période déclarée. end=None signifie « toujours en cours », Unknown « finie, date inconnue »."""

    start: Occurrence
    end: Occurrence | None

    def __post_init__(self) -> None:
        first = bounds(self.start)
        last = bounds(self.end) if self.end is not None else None
        if first and last and last[1] < first[0]:
            raise InvalidTemporal("la fin précède le début")


def parse_period(raw: object) -> Period:
    if not isinstance(raw, Mapping) or set(raw) != {"start", "end"}:
        raise InvalidTemporal("une période a un début et une fin")
    return Period(parse(raw["start"]), None if raw["end"] is None else parse(raw["end"]))
