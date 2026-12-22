"""CMD-16 par le service : succès, refus, rejeu, pannes et concurrence."""

import threading
from datetime import date, timedelta
from unittest.mock import patch

from django.db import connection, transaction

from pis_server.access.models import Grant, PersonalSpace
from pis_server.commitments.models import Commitment
from pis_server.core import clock
from pis_server.core.errors import Refusal
from pis_server.core.models import CommandReceipt, SuccessTrace
from pis_server.documents.models import Document, DocumentVersion, Evidence, EvidenceLink
from pis_server.domain.temporal import Day
from pis_server.provenance.models import ReconciliationCase, ResolutionDecision
from pis_server.timeline import corrections
from pis_server.timeline.corrections import CorrectLifeEvent, correct_life_event
from pis_server.timeline.models import EventContext, EventRevision, EventSubject, LifeEvent, RevisionAssertion
from tests.base import ScenarioCase
from tests.scenario import (
    ALEX,
    AS_11,
    AS_12,
    CASE,
    EVENT,
    PDF_V1,
    SAM,
    SOURCE_PDF,
    SPACE_A,
    assertion,
    at,
    candidate,
    open_case,
    pdf,
    support,
    uid,
)


def go(key="cmd1", version=1, case_version=1, chosen=AS_12, case=CASE, who=ALEX):
    command = CorrectLifeEvent(EVENT, version, case, case_version, chosen)
    return correct_life_event(who, uid(key), command)


class Correction(ScenarioCase):
    def setUp(self):
        super().setUp()
        self.now = at(20, 12)
        patcher = patch.object(clock, "now", side_effect=lambda: self.now)
        patcher.start()
        self.addCleanup(patcher.stop)

    def refused(self, code, **changes):
        before = self.snapshot()
        with self.assertRaises(Refusal) as caught:
            go(**changes)
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(self.snapshot(), before)

    def test_full_journey(self):
        self.assertEqual(go(), 2)
        old, new = EventRevision.objects.order_by("revision_no")
        self.assertEqual((old.superseded_at, new.recorded_at), (self.now, self.now))
        self.assertEqual((new.previous_id, new.title, new.superseded_at), (old.id, old.title, None))
        choices = RevisionAssertion.objects.order_by("revision_no").values_list("assertion_id", flat=True)
        self.assertEqual(list(choices), [AS_11, AS_12])
        for copied in (EventSubject, EventContext):
            self.assertEqual(copied.objects.filter(revision_no=2).count(), 1)
        event, case, decision = (
            LifeEvent.objects.get(),
            ReconciliationCase.objects.get(),
            ResolutionDecision.objects.get(),
        )
        self.assertEqual((event.current_revision_id, event.current_revision_no), (new.id, 2))
        self.assertEqual((case.state, case.case_version, case.resolved_at), ("RESOLVED", 2, self.now))
        self.assertEqual((decision.seen_case_version, decision.result_revision_no), (1, 2))
        self.assertEqual(SuccessTrace.objects.get().effect_id, decision.id)

    def test_commitment_is_untouched(self):
        go()
        row = Commitment.objects.get()
        self.assertEqual((row.state, row.due_on, row.row_version), ("OPEN", date(2027, 11, 12), 1))

    def test_replay_writes_nothing(self):
        go()
        before = self.snapshot()
        self.assertEqual(go(), 2)
        self.assertEqual(self.snapshot(), before)

    def test_same_key_other_intent(self):
        go()
        self.refused("command_conflict", case_version=2)

    def test_expired_receipt(self):
        go()
        self.now = CommandReceipt.objects.get().expires_at
        self.refused("reconciliation_required")

    def test_new_key_on_old_revision(self):
        go()
        self.refused("revision_conflict", key="cmd2")

    def test_case_changed_while_reading(self):
        ReconciliationCase.objects.update(case_version=2)
        self.refused("case_conflict")
        self.assertEqual(go(case_version=2), 2)

    def test_proof_withdrawn(self):
        EvidenceLink.objects.filter(assertion_id=AS_12).update(
            revoked_at=at(19, 9), revoked_by=ALEX, revoked_reason="Erreur"
        )
        self.refused("invalid_selection")

    def test_file_unavailable(self):
        DocumentVersion.objects.update(availability="UNAVAILABLE")
        self.refused("invalid_selection")

    def test_same_value(self):
        same = assertion("as_A3", Day(date(2026, 11, 11)), SOURCE_PDF, at(18, 9, 9))
        candidate(CASE, same)
        support(same)
        self.refused("no_value_change", chosen=same)

    def test_current_value_is_not_a_choice(self):
        self.refused("invalid_selection", chosen=AS_11)

    def test_sam_sees_nothing(self):
        self.refused("not_found", who=SAM)

    def test_right_withdrawn_then_replay(self):
        go()
        Grant.objects.filter(principal_id=ALEX, action="timeline.read").update(status="REVOKED")
        self.refused("not_found")

    def test_each_right_is_required(self):
        for action in ("timeline.write", "timeline.read", "document.read"):
            with self.subTest(action):
                right = Grant.objects.filter(principal_id=ALEX, action=action)
                right.update(status="REVOKED")
                self.refused("not_found")
                right.update(status="ACTIVE")

    def test_suspended_space(self):
        PersonalSpace.objects.filter(id=SPACE_A).update(status="SUSPENDED")
        self.refused("not_found")

    def test_right_window_end_is_excluded(self):
        Grant.objects.filter(principal_id=ALEX).update(valid_until=self.now)
        self.refused("not_found")

    def test_clock_going_back(self):
        go()
        case = open_case(
            "case_2", 2, assertion("as_A4", Day(date(2026, 11, 13)), SOURCE_PDF, at(18, 9)), at(18, 9)
        )
        support(uid("as_A4"))
        self.now -= timedelta(days=1)
        self.refused("service_unavailable", key="cmd3", version=2, chosen=uid("as_A4"), case=case)

    def test_failure_at_each_write(self):
        before = self.snapshot()
        for model, method in (
            (EventRevision, "create"),
            (EventSubject, "bulk_create"),
            (EventContext, "bulk_create"),
            (RevisionAssertion, "bulk_create"),
            (ResolutionDecision, "create"),
            (CommandReceipt, "create"),
            (SuccessTrace, "create"),
        ):
            with self.subTest(model.__name__):
                with (
                    patch.object(model.objects, method, side_effect=RuntimeError),
                    self.assertRaises(RuntimeError),
                ):
                    go()
                self.assertEqual(self.snapshot(), before)
        self.assertEqual(go(), 2)

    def test_newer_pdf_keeps_the_proof(self):
        with transaction.atomic():
            pdf("pdf_v2", 2)
            Document.objects.update(current_version_no=2)
        proof = Evidence.objects.get()
        self.assertEqual((proof.document_version_id, proof.page_no), (PDF_V1, 1))
        self.assertEqual(go(), 2)


class Concurrency(ScenarioCase):
    def both(self, *keys):
        gate, results = threading.Barrier(len(keys), timeout=5), []

        def lock(space_id):
            gate.wait()
            original(space_id)

        def run(key):
            try:
                results.append(go(key))
            except Refusal as error:
                results.append(error.code)
            finally:
                connection.close()

        original = corrections.lock_space
        with patch.object(corrections, "lock_space", lock):
            threads = [threading.Thread(target=run, args=(key,)) for key in keys]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(15)
        self.assertEqual(EventRevision.objects.count(), 2)
        return sorted(results, key=str)

    def test_two_corrections(self):
        self.assertEqual(self.both("c1", "c2"), [2, "revision_conflict"])

    def test_same_command_twice(self):
        self.assertEqual(self.both("c1", "c1"), [2, 2])

    def test_right_expires_while_waiting(self):
        Grant.objects.filter(principal_id=ALEX, action="timeline.write").update(
            valid_until=clock.now() + timedelta(seconds=0.6)
        )
        results, waiting = [], threading.Event()
        original = corrections.lock_space

        def lock(space_id):
            waiting.set()
            original(space_id)

        def run():
            try:
                results.append(go())
            except Refusal as error:
                results.append(error.code)
            finally:
                connection.close()

        thread = threading.Thread(target=run)
        with patch.object(corrections, "lock_space", lock), transaction.atomic():
            original(SPACE_A)
            thread.start()
            waiting.wait(5)
            thread.join(1)
            self.assertTrue(thread.is_alive())  # la commande attend bien le verrou
        thread.join(5)
        self.assertEqual(results, ["not_found"])
