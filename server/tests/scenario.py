"""Cas fictif PIS-R1-ATTESTATION-01 : Alex a déclaré le 11 novembre, le PDF indique le 12."""

from datetime import UTC, date, datetime
from uuid import NAMESPACE_URL, UUID, uuid5

from django.db import transaction

from pis_server.access.models import Grant, PersonalSpace, SpaceBinding
from pis_server.commitments.models import Commitment, CommitmentLink
from pis_server.documents.models import Document, DocumentVersion, Evidence, EvidenceLink
from pis_server.domain.temporal import Day, Occurrence
from pis_server.identity.models import User
from pis_server.provenance.models import (
    Assertion,
    CaseCandidate,
    ReconciliationCase,
    SourceRecord,
    SourceSystem,
)
from pis_server.registry.models import LifeContext, Person, PrimaryPersonBinding
from pis_server.timeline.models import EventContext, EventRevision, EventSubject, LifeEvent, RevisionAssertion

VERSION = "0.1.0-proposed"
RIGHTS = ("timeline.read", "timeline.write", "document.read", "document.write", "commitment.write")


def uid(name: str) -> UUID:
    return uuid5(NAMESPACE_URL, "pis-test/" + name)


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=UTC)


ALEX, SAM, SPACE_A, SPACE_B = uid("alex"), uid("sam"), uid("space_A"), uid("space_B")
PERSON, CONTEXT, EVENT, CASE = uid("person_A1"), uid("ctx_A1"), uid("event_A1"), uid("case_A1")
AS_11, AS_12, PDF_V1, EVIDENCE = uid("as_A1"), uid("as_A2"), uid("pdf_v1"), uid("evidence")
SOURCE_PDF = uid("src_A2")


def own_space(space: UUID, user: UUID, person: UUID, name: str) -> None:
    User.objects.create(id=user, username=name)
    PersonalSpace.objects.create(id=space, created_at=at(18, 8))
    SpaceBinding.objects.create(space_id=space, principal_id=user, created_at=at(18, 8))
    for action in RIGHTS:
        Grant.objects.create(
            space_id=space, principal_id=user, action=action, valid_from=at(18, 8), granted_by=user
        )
    Person.objects.create(
        id=person, space_id=space, display_name=name, created_at=at(18, 8), updated_at=at(18, 8)
    )
    PrimaryPersonBinding.objects.create(
        space_id=space, person_id=person, created_at=at(18, 8), created_by=user
    )


def assertion(name: str, value: Occurrence, source: UUID, when: datetime) -> UUID:
    return Assertion.objects.create(
        id=uid(name),
        space_id=SPACE_A,
        event_id=EVENT,
        source_record_id=source,
        recorded_at=when,
        recorded_by=ALEX,
        **Assertion.columns(value),
    ).id


def support(assertion_id: UUID, relation: str = "SUPPORTS") -> None:
    EvidenceLink.objects.create(
        space_id=SPACE_A,
        evidence_id=EVIDENCE,
        assertion_id=assertion_id,
        relation_code=relation,
        created_at=at(18, 9, 6),
        created_by=ALEX,
    )


def candidate(case: UUID, assertion_id: UUID) -> None:
    CaseCandidate.objects.create(
        space_id=SPACE_A, event_id=EVENT, case_id=case, assertion_id=assertion_id, eligible=True
    )


def open_case(name: str, base: int, assertion_id: UUID, when: datetime) -> UUID:
    case = ReconciliationCase.objects.create(
        id=uid(name),
        space_id=SPACE_A,
        event_id=EVENT,
        base_revision_no=base,
        opened_at=when,
        opened_by=ALEX,
    )
    candidate(case.id, assertion_id)
    return case.id


def pdf(name: str, number: int) -> UUID:
    return DocumentVersion.objects.create(
        id=uid(name),
        space_id=SPACE_A,
        document_id=uid("document"),
        version_no=number,
        storage_key=f"test/{name}",
        original_filename="attestation.pdf",
        media_type="application/pdf",
        byte_size=1000,
        sha256="0" * 64,
        availability="READY",
        created_at=at(18, 9, 4),
        created_by=ALEX,
    ).id


@transaction.atomic
def seed() -> None:
    own_space(SPACE_A, ALEX, PERSON, "Alex Démo")
    own_space(SPACE_B, SAM, uid("person_B1"), "Sam Démo")
    LifeContext.objects.create(
        id=CONTEXT,
        space_id=SPACE_A,
        person_id=PERSON,
        kind_code="FORMATION",
        kind_version=VERSION,
        label="Parcours Alpha",
        period={
            "start": {"kind": "MONTH", "year": 2022, "month": 9},
            "end": {"kind": "MONTH", "year": 2023, "month": 6},
        },
        created_at=at(18, 8),
        updated_at=at(18, 8),
    )
    for name, kind in (("manual", "MANUAL_ENTRY"), ("files", "LOCAL_FILE")):
        SourceSystem.objects.create(
            id=uid(name), space_id=SPACE_A, kind_code=kind, kind_version=VERSION, label=name
        )
    declared = SourceRecord.objects.create(
        id=uid("src_A1"),
        space_id=SPACE_A,
        source_id=uid("manual"),
        capture_key="k1",
        captured_at=at(18, 9),
        actor_id=ALEX,
    )
    LifeEvent.objects.create(
        id=EVENT,
        space_id=SPACE_A,
        type_code="learning.attestation_received",
        type_version=VERSION,
        current_revision_id=uid("rev1"),
        current_revision_no=1,
        created_at=at(18, 9, 1),
        created_by=ALEX,
    )
    revision = {"space_id": SPACE_A, "event_id": EVENT, "revision_no": 1}
    EventRevision.objects.create(
        id=uid("rev1"),
        **revision,
        title="Attestation reçue",
        reason_code="INITIAL",
        recorded_at=at(18, 9, 1),
        recorded_by=ALEX,
    )
    EventSubject.objects.create(**revision, person_id=PERSON, role="PRIMARY")
    EventContext.objects.create(**revision, context_id=CONTEXT, person_id=PERSON)
    assertion("as_A1", Day(date(2026, 11, 11)), declared.id, at(18, 9, 1))
    RevisionAssertion.objects.create(**revision, assertion_id=AS_11)

    Document.objects.create(
        id=uid("document"),
        space_id=SPACE_A,
        title="Attestation Parcours Alpha",
        current_version_no=1,
        created_at=at(18, 9, 4),
        created_by=ALEX,
    )
    pdf("pdf_v1", 1)
    SourceRecord.objects.create(
        id=SOURCE_PDF,
        space_id=SPACE_A,
        source_id=uid("files"),
        capture_key="k2",
        document_version_id=PDF_V1,
        observed_at=at(18, 9, 5),
        captured_at=at(18, 9, 6),
        actor_id=ALEX,
    )
    assertion("as_A2", Day(date(2026, 11, 12)), SOURCE_PDF, at(18, 9, 6))
    Evidence.objects.create(
        id=EVIDENCE,
        space_id=SPACE_A,
        document_version_id=PDF_V1,
        page_no=1,
        created_at=at(18, 9, 6),
        created_by=ALEX,
    )
    support(AS_11, "CONTRADICTS")
    support(AS_12)
    open_case("case_A1", 1, AS_12, at(18, 9, 7))
    renewal = Commitment.objects.create(
        space_id=SPACE_A,
        label="Renouveler l'attestation",
        due_on=date(2027, 11, 12),
        created_at=at(18, 9, 8),
        created_by=ALEX,
    )
    CommitmentLink.objects.create(
        space_id=SPACE_A, commitment_id=renewal.id, event_id=EVENT, created_at=at(18, 9, 8), created_by=ALEX
    )
