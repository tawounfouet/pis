"""Règles pures, comparées au corpus commun contracts/kernel/v1/cases11.csv."""

import csv
import json
from datetime import date
from pathlib import Path
from unittest import TestCase
from uuid import UUID

from pis_server.domain.correction import COUNTER_MAX, Claim, Rejected, plan_correction
from pis_server.domain.temporal import (
    Day,
    InvalidTemporal,
    Month,
    Unknown,
    Year,
    dump,
    match_day,
    parse,
    parse_period,
)

CONTRACTS = Path(__file__).parents[2] / "contracts"


def cases(prefix: str) -> list[dict[str, str]]:
    with (CONTRACTS / "kernel/v1/cases11.csv").open(encoding="utf-8", newline="") as file:
        return [row for row in csv.DictReader(file) if row["id"].startswith(prefix)]


class KernelCorpus(TestCase):
    def test_match_day(self):
        rows = cases("D")
        self.assertEqual(len(rows), 12)
        for row in rows:
            with self.subTest(row["id"]):
                year, month = (int(n) for n in row["x"].split("-")[:2]) if row["x"] else (0, 0)
                value = {
                    "DAY": lambda text=row["x"]: Day(date.fromisoformat(text)),
                    "MONTH": lambda y=year, m=month: Month(y, m),
                    "UNKNOWN": Unknown,
                }[row["variant"]]()
                self.assertEqual(match_day(value, date.fromisoformat(row["y"])), row["expected"])

    def test_plan_correction(self):
        """P07 et P08 portent sur l'action et le motif, contrôlés ici par le contrat HTTP."""
        event, other, a, b = (UUID(int=n) for n in range(1, 5))
        eleven, twelve = Day(date(2026, 11, 11)), Day(date(2026, 11, 12))
        rows = [row for row in cases("P") if row["variant"] not in ("wrong_action", "wrong_reason")]
        self.assertEqual(len(rows), 14)
        for row in rows:
            with self.subTest(row["id"]):
                kind = row["variant"]
                before = Claim(a, event, "occurrence", Unknown() if "unknown" in kind else eleven)
                after = Claim(
                    a if kind == "same_id" else b,
                    other if kind == "other_event" else event,
                    "issued_at" if kind == "issued" else "occurrence",
                    {"same_value": eleven, "both_unknown": Unknown(), "to_month": Month(2026, 11)}.get(
                        kind, twelve
                    ),
                )
                chosen = a if kind == "wrong_choice" else after.assertion_id
                try:
                    got = str(
                        plan_correction(before, after, chosen, int(row["x"]), int(row["y"]), limit=2**63 - 1)
                    )
                except Rejected as error:
                    got = error.code
                self.assertEqual(got, row["expected"])

    def test_attestation_fixture(self):
        folder = CONTRACTS / "fixtures/attestation/v1"
        given = json.loads((folder / "input.json").read_text(encoding="utf-8"))
        plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))

        def claim(raw):
            return Claim(
                UUID(raw["assertion_id"]), UUID(raw["event_id"]), raw["predicate"], parse(raw["value"])
            )

        after, decision = claim(given["candidate"]), given["decision"]
        number = plan_correction(
            claim(given["current"]),
            after,
            UUID(decision["selected_assertion_id"]),
            given["current"]["revision_no"],
            decision["expected_revision_no"],
        )
        self.assertEqual((number, dump(after.value)), (plan["next_revision_no"], plan["occurrence"]))


class Temporal(TestCase):
    def test_year(self):
        self.assertEqual(match_day(Year(2026), date(2026, 11, 12)), "POSSIBLE")
        self.assertEqual(match_day(Year(2025), date(2026, 11, 12)), "OUTSIDE")

    def test_round_trip(self):
        for value in (Day(date(2024, 2, 29)), Month(2026, 11), Year(2026), Unknown()):
            self.assertEqual(parse(dump(value)), value)

    def test_browser_limit(self):
        event, a, b = (UUID(int=n) for n in range(1, 4))
        old, new = Claim(a, event, "occurrence", Unknown()), Claim(b, event, "occurrence", Year(2026))
        with self.assertRaises(Rejected) as caught:
            plan_correction(old, new, b, COUNTER_MAX, COUNTER_MAX)
        self.assertEqual(caught.exception.code, "REVISION_LIMIT")


def day(text):
    return {"kind": "DAY", "date": text}


def month(year, number):
    return {"kind": "MONTH", "year": year, "month": number}


def year(number):
    return {"kind": "YEAR", "year": number}


UNKNOWN = {"kind": "UNKNOWN"}
GOOD_PERIODS = [
    (month(2022, 9), month(2023, 6)),
    (year(2019), None),
    (UNKNOWN, year(2020)),
    (year(2020), UNKNOWN),
    (month(2020, 12), year(2020)),
    (day("2024-02-29"), day("2024-02-29")),
]
BAD_PERIODS = [
    (month(2023, 6), month(2022, 9)),
    (day("2026-02-29"), None),
    (month(2020, 13), None),
    ({**UNKNOWN, "date": "2020-01-01"}, None),
    (None, None),
    ({"kind": "MONTH", "year": 2020}, None),
    (year(2020.5), None),
    (year(True), None),
    (year("2020"), None),
    ({"kind": "DAY"}, None),
    ({}, None),
]


class Periods(TestCase):
    """La même liste est relue par la base dans test_database.py."""

    def test_accepted(self):
        for start, end in GOOD_PERIODS:
            parse_period({"start": start, "end": end})

    def test_refused(self):
        for start, end in BAD_PERIODS:
            with self.subTest(start=start, end=end), self.assertRaises(InvalidTemporal):
                parse_period({"start": start, "end": end})
