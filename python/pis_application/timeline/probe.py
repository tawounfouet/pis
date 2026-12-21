from pis_application.contracts.calendar import Match, MonthQuery
from pis_application.ports.kernel import CalendarPort, InvalidReply


def probe(port: CalendarPort, request: MonthQuery) -> Match:
    if type(request) is not MonthQuery:
        raise TypeError("INVALID_QUERY")
    outcome = port.match_day(request)
    if type(outcome) is not Match or outcome not in (Match.POSSIBLE, Match.OUTSIDE):
        raise InvalidReply("BRIDGE_INVALID")
    return outcome
