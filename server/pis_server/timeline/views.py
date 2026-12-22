from uuid import UUID

from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pis_server.core.http import counter, exact_object, identifier, literal
from pis_server.timeline.corrections import CorrectLifeEvent, correct_life_event
from pis_server.timeline.queries import correction_result, reconciliation_view


@method_decorator(never_cache, name="dispatch")
class CorrectionView(APIView):
    def post(self, request: Request, event_id: UUID) -> Response:
        command_id = identifier(request.headers.get("Idempotency-Key"))
        body = exact_object(
            request.data,
            "schema_version",
            "expected_version",
            "case_id",
            "expected_case_version",
            "correction",
        )
        choice = exact_object(body["correction"], "kind", "assertion_id", "reason_code")
        literal(body["schema_version"], "2")
        literal(choice["kind"], "SELECT_EXISTING_ASSERTION")
        literal(choice["reason_code"], "DOCUMENT_RECONCILIATION")
        command = CorrectLifeEvent(
            event_id=event_id,
            expected_version=counter(body["expected_version"]),
            case_id=identifier(body["case_id"]),
            expected_case_version=counter(body["expected_case_version"]),
            assertion_id=identifier(choice["assertion_id"]),
        )
        applied = correct_life_event(request.user.pk, command_id, command)
        # Nouvelle lecture sous les droits du moment : l'effet est acquis même si elle est refusée.
        return Response(correction_result(request.user.pk, event_id, applied))


@method_decorator(never_cache, name="dispatch")
class ReconciliationCaseView(APIView):
    def get(self, request: Request, event_id: UUID, case_id: UUID) -> Response:
        return Response(reconciliation_view(request.user.pk, event_id, case_id))
