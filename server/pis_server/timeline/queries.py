"""Lectures autorisées. Chaque vue vient d'un seul instantané de la base."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from django.db import connection, transaction

from pis_server.access.services import require, space_of
from pis_server.core import clock
from pis_server.core.errors import Refusal
from pis_server.domain.temporal import dump
from pis_server.provenance.models import Assertion, ReconciliationCase
from pis_server.timeline.corrections import current_assertion, selectable_candidates
from pis_server.timeline.models import LifeEvent


@contextmanager
def _visible_event(principal_id: UUID, event_id: UUID, *rights: str) -> Iterator[LifeEvent]:
    with transaction.atomic(durable=True):
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        space_id = space_of(principal_id)
        require(principal_id, space_id, rights, clock.now())
        event = LifeEvent.objects.filter(space_id=space_id, id=event_id).first()
        if event is None:
            raise Refusal("not_found")
        yield event


def correction_result(principal_id: UUID, event_id: UUID, applied_revision: int) -> dict[str, object]:
    """Réponse à CMD-16 : l'effet de la commande et l'état affiché aujourd'hui."""
    with _visible_event(principal_id, event_id, "timeline.read") as event:
        return {
            "schema_version": "2",
            "event_id": str(event.id),
            "applied_revision": applied_revision,
            "current_revision": event.current_revision_no,
            "occurrence": dump(current_assertion(event).value),
        }


def reconciliation_view(principal_id: UUID, event_id: UUID, case_id: UUID) -> dict[str, object]:
    """QRY-08 : la valeur actuelle, les autres choix et les deux versions à renvoyer."""

    def choice(row: Assertion) -> dict[str, object]:
        return {"assertion_id": str(row.id), "value": dump(row.value)}

    with _visible_event(principal_id, event_id, "timeline.read", "document.read") as event:
        case = ReconciliationCase.objects.filter(
            space_id=event.space_id, event_id=event.id, id=case_id
        ).first()
        if case is None:
            raise Refusal("not_found")
        if case.state != "OPEN" or case.base_revision_no != event.current_revision_no:
            raise Refusal("case_conflict")
        candidates = selectable_candidates(event.space_id, case.id).values("assertion_id")
        others = Assertion.objects.filter(space_id=event.space_id, id__in=candidates)
        return {
            "schema_version": "2",
            "event_id": str(event.id),
            "current_revision": event.current_revision_no,
            "case_id": str(case.id),
            "case_version": case.case_version,
            "base_revision_no": case.base_revision_no,
            "predicate": case.predicate,
            "current": choice(current_assertion(event)),
            "alternatives": [choice(row) for row in others.order_by("recorded_at", "id")],
        }
