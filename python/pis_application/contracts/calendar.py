"""Sonde du seul cas MONTH du contrat pik.match_day.v1."""
from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class Match(StrEnum):
    EXACT = "EXACT"
    POSSIBLE = "POSSIBLE"
    OUTSIDE = "OUTSIDE"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class MonthQuery:
    year: int
    month: int
    query: date

    def __post_init__(self) -> None:
        if type(self.year) is not int or type(self.month) is not int or type(self.query) is not date:
            raise TypeError("INVALID_TYPE")
        date(self.year, self.month, 1)
