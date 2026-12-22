from django.db import models
from django.db.models import Q

from pis_server.core.fields import in_space, pk, positive, space, text_size


class Commitment(models.Model):
    """Engagement. Une date atteinte ou une correction ne le termine jamais."""

    id = pk()
    space = space()
    label = models.TextField()
    due_on = models.DateField(null=True)
    state = models.TextField(default="OPEN")
    closed_at = models.DateTimeField(null=True)
    closed_by = models.UUIDField(null=True)
    cancel_reason = models.TextField(null=True)
    row_version = models.BigIntegerField(default=1)
    created_at = models.DateTimeField()
    created_by = models.UUIDField()

    class Meta:
        db_table = "commitments_commitment"
        constraints = [
            text_size("commitment_label_size", "label", 200),
            positive("commitment_version", "row_version"),
            in_space("commitment_in_space"),
            models.CheckConstraint(
                name="commitment_state",
                condition=Q(state="OPEN", closed_at=None, closed_by=None, cancel_reason=None)
                | Q(state="COMPLETED", closed_at__isnull=False, closed_by__isnull=False, cancel_reason=None)
                | Q(
                    state="CANCELLED",
                    closed_at__isnull=False,
                    closed_by__isnull=False,
                    cancel_reason__isnull=False,
                ),
            ),
        ]


class CommitmentLink(models.Model):
    pk = models.CompositePrimaryKey("space_id", "commitment_id", "event_id")
    space = space()
    commitment_id = models.UUIDField()
    event_id = models.UUIDField()
    created_at = models.DateTimeField()
    created_by = models.UUIDField()

    class Meta:
        db_table = "commitments_commitment_link"
