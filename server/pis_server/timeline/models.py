from django.db import models
from django.db.models import F, Q

from pis_server.core.fields import in_space, one_of, pk, positive, space, text_size


class LifeEvent(models.Model):
    """Identité stable d'un fait. Pointe toujours vers sa révision ouverte."""

    id = pk()
    space = space()
    type_code = models.TextField()
    type_version = models.TextField()
    lifecycle = models.TextField(default="ACTIVE")
    current_revision_id = models.UUIDField()
    current_revision_no = models.BigIntegerField()
    created_at = models.DateTimeField()
    created_by = models.UUIDField()

    class Meta:
        db_table = "timeline_life_event"
        constraints = [
            one_of(
                "event_type",
                "type_code",
                (
                    "learning.attestation_received",
                    "personal.milestone_recorded",
                    "personal.experience_recorded",
                ),
            ),
            one_of("event_lifecycle", "lifecycle", ("ACTIVE", "RETRACTED")),
            positive("event_head_no", "current_revision_no"),
            in_space("event_in_space"),
        ]


class EventRevision(models.Model):
    """Représentation d'un événement. Figée : seule sa fermeture est possible, une fois."""

    id = pk()
    space = space()
    event_id = models.UUIDField()
    revision_no = models.BigIntegerField()
    previous_id = models.UUIDField(null=True)
    previous_no = models.BigIntegerField(null=True)
    title = models.TextField()
    summary = models.TextField(null=True)
    effect_period = models.JSONField(null=True)  # forme contrôlée par pis_period_ok()
    reason_code = models.TextField()
    recorded_at = models.DateTimeField()
    recorded_by = models.UUIDField()
    superseded_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "timeline_event_revision"
        constraints = [
            text_size("revision_title_size", "title", 200),
            one_of("revision_reason", "reason_code", ("INITIAL", "SOURCE_REVIEW")),
            in_space("revision_in_space"),
            in_space("revision_no_unique", "event_id", "revision_no"),
            in_space("revision_identity", "event_id", "id", "revision_no"),
            models.CheckConstraint(
                name="revision_chain",
                condition=Q(revision_no=1, previous_id=None, previous_no=None)
                | Q(
                    revision_no__gt=1,
                    previous_id__isnull=False,
                    previous_no__isnull=False,
                    previous_no=F("revision_no") - 1,
                ),
            ),
            models.CheckConstraint(
                name="revision_window",
                condition=Q(superseded_at=None) | Q(superseded_at__gte=F("recorded_at")),
            ),
            models.UniqueConstraint(
                name="one_open_revision", fields=["space", "event_id"], condition=Q(superseded_at=None)
            ),
        ]
        indexes = [
            models.Index(
                F("space"),
                F("recorded_at").desc(),
                F("event_id"),
                name="timeline_page",
                condition=Q(superseded_at=None),
            )
        ]


class EventSubject(models.Model):
    pk = models.CompositePrimaryKey("space_id", "event_id", "revision_no", "person_id")
    space = space()
    event_id = models.UUIDField()
    revision_no = models.BigIntegerField()
    person_id = models.UUIDField()
    role = models.TextField()

    class Meta:
        db_table = "timeline_event_subject"
        constraints = [
            one_of("subject_role", "role", ("PRIMARY", "PARTICIPANT")),
            models.UniqueConstraint(
                name="one_primary_subject",
                fields=["space", "event_id", "revision_no"],
                condition=Q(role="PRIMARY"),
            ),
        ]


class EventContext(models.Model):
    pk = models.CompositePrimaryKey("space_id", "event_id", "revision_no", "context_id")
    space = space()
    event_id = models.UUIDField()
    revision_no = models.BigIntegerField()
    context_id = models.UUIDField()
    person_id = models.UUIDField()

    class Meta:
        db_table = "timeline_event_context"


class RevisionAssertion(models.Model):
    """Valeur retenue par une révision pour un champ."""

    pk = models.CompositePrimaryKey("space_id", "event_id", "revision_no", "predicate")
    space = space()
    event_id = models.UUIDField()
    revision_no = models.BigIntegerField()
    predicate = models.TextField(default="occurrence")
    assertion_id = models.UUIDField()

    class Meta:
        db_table = "timeline_revision_assertion"
        constraints = [in_space("choice_identity", "event_id", "revision_no", "predicate", "assertion_id")]
