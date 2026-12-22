from datetime import date

from django.db import models
from django.db.models import Q

from pis_server.core.fields import in_space, one_of, pk, positive, space
from pis_server.domain.temporal import Day, Month, Occurrence, Unknown, Year

WITH_RESULT = ("ACCEPT_CANDIDATE", "ENTER_CORRECTION")


class SourceSystem(models.Model):
    id = pk()
    space = space()
    kind_code = models.TextField()
    kind_version = models.TextField()
    label = models.TextField()

    class Meta:
        db_table = "provenance_source_system"
        constraints = [
            one_of("source_kind", "kind_code", ("MANUAL_ENTRY", "LOCAL_FILE")),
            in_space("source_in_space"),
        ]


class SourceRecord(models.Model):
    """Ce qui a été dit ou lu, par qui et quand. Figé après création."""

    id = pk()
    space = space()
    source_id = models.UUIDField()
    capture_key = models.TextField()
    document_version_id = models.UUIDField(null=True)
    observed_at = models.DateTimeField(null=True)
    captured_at = models.DateTimeField()
    actor_id = models.UUIDField()

    class Meta:
        db_table = "provenance_source_record"
        constraints = [
            in_space("record_in_space"),
            in_space("record_capture_once", "source_id", "capture_key"),
        ]


class Assertion(models.Model):
    """Valeur affirmée par une source. Figée après création."""

    id = pk()
    space = space()
    event_id = models.UUIDField()
    predicate = models.TextField(default="occurrence")
    value_kind = models.TextField()
    value_day = models.DateField(null=True)
    value_year = models.SmallIntegerField(null=True)
    value_month = models.SmallIntegerField(null=True)
    source_record_id = models.UUIDField()
    recorded_at = models.DateTimeField()
    recorded_by = models.UUIDField()

    class Meta:
        db_table = "provenance_assertion"
        constraints = [
            one_of("assertion_predicate", "predicate", ("occurrence",)),
            in_space("assertion_in_space"),
            in_space("assertion_of_event", "event_id", "predicate", "id"),
            models.CheckConstraint(
                name="assertion_value",
                condition=Q(
                    value_kind="DAY",
                    value_day__isnull=False,
                    value_day__range=(date.min, date.max),
                    value_year=None,
                    value_month=None,
                )
                | Q(
                    value_kind="MONTH",
                    value_day=None,
                    value_year__isnull=False,
                    value_year__range=(1, 9999),
                    value_month__isnull=False,
                    value_month__range=(1, 12),
                )
                | Q(
                    value_kind="YEAR",
                    value_day=None,
                    value_year__isnull=False,
                    value_year__range=(1, 9999),
                    value_month=None,
                )
                | Q(value_kind="UNKNOWN", value_day=None, value_year=None, value_month=None),
            ),
        ]

    @property
    def value(self) -> Occurrence:
        match self.value_kind:
            case "DAY":
                return Day(self.value_day)
            case "MONTH":
                return Month(self.value_year, self.value_month)
            case "YEAR":
                return Year(self.value_year)
            case "UNKNOWN":
                return Unknown()
        raise ValueError("forme de date illisible")

    @staticmethod
    def columns(value: Occurrence) -> dict[str, object]:
        match value:
            case Day(day):
                return {"value_kind": "DAY", "value_day": day}
            case Month(year, month):
                return {"value_kind": "MONTH", "value_year": year, "value_month": month}
            case Year(year):
                return {"value_kind": "YEAR", "value_year": year}
            case Unknown():
                return {"value_kind": "UNKNOWN"}


class ReconciliationCase(models.Model):
    """Question posée quand deux valeurs divergent. case_version change avec les choix possibles."""

    id = pk()
    space = space()
    event_id = models.UUIDField()
    predicate = models.TextField(default="occurrence")
    base_revision_no = models.BigIntegerField()
    case_version = models.BigIntegerField(default=1)
    state = models.TextField(default="OPEN")
    opened_at = models.DateTimeField()
    opened_by = models.UUIDField()
    resolved_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "provenance_reconciliation_case"
        constraints = [
            positive("case_version_positive", "case_version"),
            in_space("case_in_space"),
            in_space("case_of_event", "event_id", "id", "predicate"),
            models.CheckConstraint(
                name="case_state",
                condition=Q(state="OPEN", resolved_at=None) | Q(state="RESOLVED", resolved_at__isnull=False),
            ),
            models.UniqueConstraint(
                name="one_open_case", fields=["space", "event_id", "predicate"], condition=Q(state="OPEN")
            ),
        ]


class CaseCandidate(models.Model):
    """Autre valeur possible. La valeur déjà retenue n'est pas une candidate."""

    pk = models.CompositePrimaryKey("space_id", "event_id", "case_id", "predicate", "assertion_id")
    space = space()
    event_id = models.UUIDField()
    case_id = models.UUIDField()
    predicate = models.TextField(default="occurrence")
    assertion_id = models.UUIDField()
    eligible = models.BooleanField()

    class Meta:
        db_table = "provenance_case_candidate"
        indexes = [models.Index(name="cases_by_assertion", fields=["space", "assertion_id", "case_id"])]


class ResolutionDecision(models.Model):
    """Décision prise sur une version vue du dossier. Plusieurs reports, une seule conclusion."""

    id = pk()
    space = space()
    event_id = models.UUIDField()
    case_id = models.UUIDField()
    predicate = models.TextField(default="occurrence")
    seen_case_version = models.BigIntegerField()
    action_code = models.TextField()
    chosen_assertion_id = models.UUIDField(null=True)
    result_revision_no = models.BigIntegerField(null=True)
    reason_code = models.TextField()
    decided_at = models.DateTimeField()
    decided_by = models.UUIDField()

    class Meta:
        db_table = "provenance_resolution_decision"
        constraints = [
            positive("decision_seen_version", "seen_case_version"),
            in_space("decision_in_space"),
            in_space("decision_once_per_version", "case_id", "seen_case_version"),
            models.CheckConstraint(
                name="decision_result",
                condition=Q(
                    action_code__in=WITH_RESULT,
                    chosen_assertion_id__isnull=False,
                    result_revision_no__isnull=False,
                )
                | Q(
                    action_code__in=("KEEP_CURRENT", "DEFER", "REJECT_ASSOCIATION"),
                    chosen_assertion_id=None,
                    result_revision_no=None,
                ),
            ),
            models.UniqueConstraint(
                name="one_final_decision", fields=["space", "case_id"], condition=~Q(action_code="DEFER")
            ),
        ]
