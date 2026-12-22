STATUS = {
    "invalid_request": 400,
    "session_required": 403,
    "forbidden": 403,
    "not_found": 404,
    "command_conflict": 409,
    "revision_conflict": 409,
    "case_conflict": 409,
    "reconciliation_required": 409,
    "invalid_selection": 422,
    "no_value_change": 422,
    "service_unavailable": 503,
}


class Refusal(Exception):
    """Refus d'une opération. Annule la transaction en cours."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code
        self.status = STATUS[code]
