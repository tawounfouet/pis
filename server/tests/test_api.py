"""Contrat HTTP de CMD-16 et QRY-08, avec session et protection CSRF."""

import json
from unittest.mock import patch

from django.db import OperationalError
from django.test import Client

from pis_server.access.models import Grant
from pis_server.identity.models import User
from pis_server.timeline import views
from tests.base import ScenarioCase
from tests.scenario import ALEX, AS_11, AS_12, CASE, EVENT, SAM, uid

URL = f"/api/v2/life-events/{EVENT}/corrections"
CASE_URL = f"/api/v2/life-events/{EVENT}/cases/{CASE}"
KEY = str(uid("cmd1"))


def body(**changes):
    correction = {
        "kind": "SELECT_EXISTING_ASSERTION",
        "assertion_id": str(AS_12),
        "reason_code": "DOCUMENT_RECONCILIATION",
    }
    base = {
        "schema_version": "2",
        "expected_version": 1,
        "case_id": str(CASE),
        "expected_case_version": 1,
        "correction": correction,
    }
    return base | changes


class Api(ScenarioCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(User.objects.get(id=ALEX))

    def post(self, data=None, key=KEY, client=None, url=URL):
        raw = data if isinstance(data, str) else json.dumps(data or body())
        headers = {"Idempotency-Key": key} if key else {}
        return (client or self.client).post(url, raw, content_type="application/json", headers=headers)

    def check(self, response, status, code):
        self.assertEqual((response.status_code, response.json()), (status, {"error": code}))

    def test_read_then_correct(self):
        view = self.client.get(CASE_URL)
        self.assertEqual(
            view.json(),
            {
                "schema_version": "2",
                "event_id": str(EVENT),
                "current_revision": 1,
                "case_id": str(CASE),
                "case_version": 1,
                "base_revision_no": 1,
                "predicate": "occurrence",
                "current": {"assertion_id": str(AS_11), "value": {"kind": "DAY", "date": "2026-11-11"}},
                "alternatives": [
                    {"assertion_id": str(AS_12), "value": {"kind": "DAY", "date": "2026-11-12"}}
                ],
            },
        )
        self.assertIn("no-store", view["Cache-Control"])
        expected = {
            "schema_version": "2",
            "event_id": str(EVENT),
            "applied_revision": 2,
            "current_revision": 2,
            "occurrence": {"kind": "DAY", "date": "2026-11-12"},
        }
        for _ in range(2):  # la seconde demande est un nouvel essai
            response = self.post()
            self.assertEqual((response.status_code, response.json()), (200, expected))
        self.check(self.client.get(CASE_URL), 409, "case_conflict")

    def test_conflicts(self):
        self.check(self.post(body(expected_version=2)), 409, "revision_conflict")
        self.check(self.post(body(expected_case_version=2)), 409, "case_conflict")
        self.post()
        self.check(self.post(body(expected_case_version=2)), 409, "command_conflict")

    def test_malformed_requests(self):
        before = self.snapshot()
        choice = body()["correction"]
        text = json.dumps(body())
        for data in (
            body(expected_version=True),
            body(expected_version="1"),
            body(expected_version=0),
            body(expected_version=2**53),
            body(schema_version="1"),
            body(case_id=str(CASE).upper()),
            body(principal_id=str(SAM)),
            body(correction=choice | {"date": "2026-11-12"}),
            body(correction=choice | {"reason_code": "SOURCE_REVIEW"}),
            body(correction=choice | {"kind": "KEEP_CURRENT"}),
            body(correction=None),
            text.replace('"expected_version": 1', '"expected_version": 1.0'),
            text.replace('"expected_version": 1', '"expected_version": 2, "expected_version": 1'),
            "[]",
            "{",
            "[" * 60_000,
            " " * 70_000 + text,
        ):
            with self.subTest(str(data)[:80]):
                self.check(self.post(data), 400, "invalid_request")
        for key in (None, "x", KEY.upper()):
            self.check(self.post(key=key), 400, "invalid_request")
        self.assertEqual(self.snapshot(), before)

    def test_sam_and_missing_objects_look_the_same(self):
        sam = Client()
        sam.force_login(User.objects.get(id=SAM))
        missing = f"/api/v2/life-events/{uid('absent')}/corrections"
        for response in (
            self.post(client=sam),
            sam.get(CASE_URL),
            self.post(url=missing),
            self.post(body(case_id=str(uid("absent")))),
        ):
            self.check(response, 404, "not_found")

    def test_session_and_csrf(self):
        self.check(self.post(client=Client()), 403, "session_required")
        self.check(Client().get(CASE_URL), 403, "session_required")
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(User.objects.get(id=ALEX))
        self.check(self.post(client=strict), 403, "forbidden")

    def test_right_lost_between_write_and_answer(self):
        def correct_then_revoke(*args):
            applied = original(*args)
            Grant.objects.filter(principal_id=ALEX, action="timeline.read").update(status="REVOKED")
            return applied

        original = views.correct_life_event
        with patch.object(views, "correct_life_event", correct_then_revoke):
            self.check(self.post(), 404, "not_found")
        Grant.objects.filter(principal_id=ALEX).update(status="ACTIVE")
        self.assertEqual(self.post().json()["applied_revision"], 2)

    def test_database_unavailable(self):
        with patch.object(views, "correct_life_event", side_effect=OperationalError):
            self.check(self.post(), 503, "service_unavailable")
