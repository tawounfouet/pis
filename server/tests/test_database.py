"""Garanties tenues par la base, même si l'application se trompe."""

import json
from uuid import uuid4

from django.db import DatabaseError, connection, transaction

from pis_server.documents.models import Evidence
from pis_server.provenance.models import Assertion, ResolutionDecision, SourceRecord
from pis_server.registry.models import LifeContext, Person
from pis_server.timeline.models import EventContext, EventRevision, EventSubject, LifeEvent
from tests.base import ScenarioCase
from tests.scenario import (
    ALEX,
    AS_11,
    CASE,
    CONTEXT,
    EVENT,
    PERSON,
    SOURCE_PDF,
    SPACE_A,
    VERSION,
    at,
    uid,
)
from tests.test_domain import BAD_PERIODS, GOOD_PERIODS

REVISION = {"space_id": SPACE_A, "event_id": EVENT, "revision_no": 1}


class DatabaseGuarantees(ScenarioCase):
    def refused_by(self, constraint, action):
        with self.assertRaises(DatabaseError) as caught, transaction.atomic():
            action()
        self.assertEqual(caught.exception.__cause__.diag.constraint_name, constraint)

    def other_person(self):
        Person.objects.create(
            id=uid("person_A2"),
            space_id=SPACE_A,
            display_name="Sam Démo",
            created_at=at(18, 8),
            updated_at=at(18, 8),
        )
        return uid("person_A2")

    def test_revision_needs_subject_and_date(self):
        def create():
            event, revision = uuid4(), uuid4()
            LifeEvent.objects.create(
                id=event,
                space_id=SPACE_A,
                type_code="learning.attestation_received",
                type_version=VERSION,
                current_revision_id=revision,
                current_revision_no=1,
                created_at=at(18, 9),
                created_by=ALEX,
            )
            EventRevision.objects.create(
                id=revision,
                space_id=SPACE_A,
                event_id=event,
                revision_no=1,
                title="Incomplète",
                reason_code="INITIAL",
                recorded_at=at(18, 9),
                recorded_by=ALEX,
            )

        self.refused_by("revision_complete", create)

    def test_head_stays_open(self):
        self.refused_by("head_is_open", lambda: EventRevision.objects.update(superseded_at=at(20, 12)))

    def test_recorded_content_is_frozen(self):
        for model, change in (
            (EventRevision, {"title": "Autre"}),
            (Assertion, {"recorded_at": at(1, 1)}),
            (SourceRecord, {"capture_key": "autre"}),
            (EventSubject, {"role": "PARTICIPANT"}),
        ):
            with self.subTest(model.__name__):
                self.refused_by("frozen_row", lambda m=model, c=change: m.objects.update(**c))

    def test_single_primary_subject(self):
        person = self.other_person()
        self.refused_by(
            "one_primary_subject",
            lambda: EventSubject.objects.create(**REVISION, person_id=person, role="PRIMARY"),
        )

    def test_no_link_to_another_space(self):
        self.refused_by(
            "timeline_event_subject_fk2",
            lambda: EventSubject.objects.create(**REVISION, person_id=uid("person_B1"), role="PARTICIPANT"),
        )

    def test_context_belongs_to_a_subject(self):
        person, context = self.other_person(), uid("ctx_A2")
        LifeContext.objects.create(
            id=context,
            space_id=SPACE_A,
            person_id=person,
            kind_code="OTHER",
            kind_version=VERSION,
            label="Autre",
            created_at=at(18, 8),
            updated_at=at(18, 8),
        )
        for owner, constraint in (
            (person, "timeline_event_context_fk1"),
            (PERSON, "timeline_event_context_fk2"),
        ):
            self.refused_by(
                constraint,
                lambda p=owner: EventContext.objects.create(**REVISION, context_id=context, person_id=p),
            )

    def test_evidence_has_one_anchor(self):
        self.refused_by("evidence_one_anchor", lambda: Evidence.objects.update(source_record_id=SOURCE_PDF))

    def test_one_final_decision(self):
        def decide(version, action):
            ResolutionDecision.objects.create(
                space_id=SPACE_A,
                event_id=EVENT,
                case_id=CASE,
                seen_case_version=version,
                action_code=action,
                reason_code="SOURCE_REVIEW",
                decided_at=at(20, 12),
                decided_by=ALEX,
            )

        decide(1, "DEFER")
        decide(2, "DEFER")
        decide(3, "KEEP_CURRENT")
        self.refused_by("one_final_decision", lambda: decide(4, "KEEP_CURRENT"))

    def test_periods_agree_with_python(self):
        with connection.cursor() as cursor:
            for expected, periods in ((True, GOOD_PERIODS), (False, BAD_PERIODS)):
                for start, end in periods:
                    with self.subTest(start=start, end=end):
                        raw = json.dumps({"start": start, "end": end})
                        cursor.execute("SELECT pis_period_ok(%s::jsonb)", [raw])
                        self.assertIs(cursor.fetchone()[0], expected)
        self.refused_by(
            "context_period_ok",
            lambda: LifeContext.objects.filter(id=CONTEXT).update(period={"start": None, "end": None}),
        )

    def test_assertion_shape(self):
        self.refused_by(
            "assertion_value",
            lambda: Assertion.objects.create(
                space_id=SPACE_A,
                event_id=EVENT,
                value_kind="MONTH",
                value_year=2026,
                source_record_id=SOURCE_PDF,
                recorded_at=at(18, 9),
                recorded_by=ALEX,
            ),
        )
        self.assertEqual(Assertion.objects.get(id=AS_11).value.day.isoformat(), "2026-11-11")
