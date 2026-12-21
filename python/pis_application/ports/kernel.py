from typing import Protocol

from pis_application.contracts.calendar import Match, MonthQuery


class KernelUnavailable(RuntimeError):
    """Le module natif requis ne peut pas être activé."""


class InvalidReply(RuntimeError):
    """La réponse obtenue ne respecte pas le contrat de la sonde."""


class CalendarPort(Protocol):
    def match_day(self, request: MonthQuery) -> Match: ...
