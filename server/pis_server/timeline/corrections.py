"""CMD-16 CorrectLifeEvent : retenir une autre valeur et créer la révision suivante."""

from dataclasses import dataclass
from uuid import UUID, uuid4

from django.db import transaction
from django.db.models import Exists, OuterRef

from pis_server.access.services import lock_space, require, space_of
from pis_server.core import clock, receipts
from pis_server.core.errors import Refusal
from pis_server.documents.models import DocumentVersion, Evidence, EvidenceLink
from pis_server.domain.correction import COUNTER_MAX, Claim, Rejected, plan_correction
from pis_server.provenance.models import Assertion, CaseCandidate, ReconciliationCase, ResolutionDecision
from pis_server.timeline.models import EventContext, EventRevision, EventSubject, LifeEvent, RevisionAssertion

OPERATION = "CorrectLifeEvent"
RIGHTS = ("timeline.write", "timeline.read", "document.read")
REJECTIONS = {
    "STALE_REVISION": "revision_conflict",
    "INVALID_SELECTION": "invalid_selection",
    "NO_VALUE_CHANGE": "no_value_change",
    "REVISION_LIMIT": "service_unavailable",
}


@dataclass(frozen=True, slots=True)
class CorrectLifeEvent:
    event_id: UUID
    expected_version: int
    case_id: UUID
    expected_case_version: int
    assertion_id: UUID

    def intent(self) -> dict[str, object]:
        return {name: getattr(self, name) for name in self.__slots__}


def selectable_candidates(space_id: UUID, case_id: UUID):
    """Candidates éligibles et étayées par une preuve active sur un fichier disponible."""
    ready = DocumentVersion.objects.filter(
        space_id=space_id, id=OuterRef("document_version_id"), availability="READY"
    )
    evidence = Evidence.objects.filter(Exists(ready), space_id=space_id, id=OuterRef("evidence_id"))
    support = EvidenceLink.objects.filter(
        Exists(evidence),
        space_id=space_id,
        assertion_id=OuterRef("assertion_id"),
        relation_code="SUPPORTS",
        revoked_at=None,
    )
    return CaseCandidate.objects.filter(Exists(support), space_id=space_id, case_id=case_id, eligible=True)


def current_assertion(event: LifeEvent) -> Assertion:
    choice = RevisionAssertion.objects.get(
        space_id=event.space_id,
        event_id=event.id,
        revision_no=event.current_revision_no,
        predicate="occurrence",
    )
    return Assertion.objects.get(space_id=event.space_id, id=choice.assertion_id)


def _claim(row: Assertion) -> Claim:
    return Claim(row.id, row.event_id, row.predicate, row.value)


def _exactly_one(count: int, code: str) -> None:
    if count != 1:
        raise Refusal(code)


def correct_life_event(principal_id: UUID, command_id: UUID, command: CorrectLifeEvent) -> int:
    """Renvoie la révision créée par cette commande, y compris lors d'un nouvel essai."""
    space_id = space_of(principal_id)
    with transaction.atomic(durable=True):
        lock_space(space_id)
        now = clock.now()  # après l'attente du verrou : le droit a pu expirer entre-temps
        require(principal_id, space_id, RIGHTS, now)
        event = LifeEvent.objects.filter(space_id=space_id, id=command.event_id).first()
        if event is None:
            raise Refusal("not_found")

        receipt = receipts.find(space_id, principal_id, OPERATION, command_id, command.intent(), now)
        if receipt is not None:
            return receipt.applied_version

        case = ReconciliationCase.objects.filter(
            space_id=space_id, event_id=event.id, id=command.case_id
        ).first()
        if case is None:
            raise Refusal("not_found")
        if event.lifecycle != "ACTIVE" or event.current_revision_no != command.expected_version:
            raise Refusal("revision_conflict")
        if (case.state, case.base_revision_no, case.case_version) != (
            "OPEN",
            command.expected_version,
            command.expected_case_version,
        ):
            raise Refusal("case_conflict")
        if not selectable_candidates(space_id, case.id).filter(assertion_id=command.assertion_id).exists():
            raise Refusal("invalid_selection")

        candidate = Assertion.objects.get(space_id=space_id, id=command.assertion_id)
        try:
            next_no = plan_correction(
                _claim(current_assertion(event)),
                _claim(candidate),
                command.assertion_id,
                event.current_revision_no,
                command.expected_version,
            )
        except Rejected as error:
            raise Refusal(REJECTIONS[error.code]) from error
        head = EventRevision.objects.get(space_id=space_id, id=event.current_revision_id)
        if now < head.recorded_at or case.case_version >= COUNTER_MAX:
            raise Refusal("service_unavailable")  # horloge qui recule ou compteur épuisé

        successor_id = uuid4()
        _write_successor(head, successor_id, next_no, command.assertion_id, principal_id, now)
        _exactly_one(
            LifeEvent.objects.filter(
                space_id=space_id,
                id=event.id,
                lifecycle="ACTIVE",
                current_revision_id=head.id,
                current_revision_no=command.expected_version,
            ).update(current_revision_id=successor_id, current_revision_no=next_no),
            "revision_conflict",
        )
        _exactly_one(
            ReconciliationCase.objects.filter(
                space_id=space_id,
                id=case.id,
                state="OPEN",
                base_revision_no=command.expected_version,
                case_version=command.expected_case_version,
            ).update(state="RESOLVED", case_version=case.case_version + 1, resolved_at=now),
            "case_conflict",
        )
        decision = ResolutionDecision.objects.create(
            space_id=space_id,
            event_id=event.id,
            case_id=case.id,
            seen_case_version=command.expected_case_version,
            action_code="ACCEPT_CANDIDATE",
            chosen_assertion_id=command.assertion_id,
            result_revision_no=next_no,
            reason_code="SOURCE_REVIEW",
            decided_at=now,
            decided_by=principal_id,
        )
        receipts.record(
            space_id,
            principal_id,
            OPERATION,
            command_id,
            command.intent(),
            effect_id=decision.id,
            target_id=event.id,
            applied_version=next_no,
            now=now,
        )
    return next_no


def _write_successor(
    head: EventRevision, new_id: UUID, new_no: int, assertion_id: UUID, author: UUID, now
) -> None:
    """Ferme la révision courante et recopie tout le reste dans la suivante."""
    _exactly_one(
        EventRevision.objects.filter(id=head.id, superseded_at=None).update(superseded_at=now),
        "revision_conflict",
    )
    scope = {"space_id": head.space_id, "event_id": head.event_id}
    EventRevision.objects.create(
        id=new_id,
        **scope,
        revision_no=new_no,
        previous_id=head.id,
        previous_no=head.revision_no,
        title=head.title,
        summary=head.summary,
        effect_period=head.effect_period,
        reason_code="SOURCE_REVIEW",
        recorded_at=now,
        recorded_by=author,
    )
    old = {**scope, "revision_no": head.revision_no}
    new = {**scope, "revision_no": new_no}
    EventSubject.objects.bulk_create(
        EventSubject(**new, person_id=s.person_id, role=s.role) for s in EventSubject.objects.filter(**old)
    )
    EventContext.objects.bulk_create(
        EventContext(**new, context_id=c.context_id, person_id=c.person_id)
        for c in EventContext.objects.filter(**old)
    )
    RevisionAssertion.objects.bulk_create(
        RevisionAssertion(
            **new,
            predicate=c.predicate,
            assertion_id=assertion_id if c.predicate == "occurrence" else c.assertion_id,
        )
        for c in RevisionAssertion.objects.filter(**old)
    )
