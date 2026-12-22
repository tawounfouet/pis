from django.db import models
from django.db.models import Q

from pis_server.core.fields import in_space, positive, space


class CommandReceipt(models.Model):
    """Permet de reconnaître une commande déjà réussie sans refaire son effet."""

    pk = models.CompositePrimaryKey("space_id", "principal_id", "operation", "command_id")
    space = space()
    principal_id = models.UUIDField()
    operation = models.TextField()
    command_id = models.UUIDField()
    comparison_version = models.IntegerField()
    comparison_token = models.TextField()
    effect_id = models.UUIDField()
    target_id = models.UUIDField()
    applied_version = models.BigIntegerField()
    expires_at = models.DateTimeField()

    class Meta:
        db_table = "core_command_receipt"
        constraints = [
            positive("receipt_comparison_version", "comparison_version"),
            positive("receipt_applied_version", "applied_version"),
            models.CheckConstraint(name="receipt_token", condition=~Q(comparison_token="")),
            in_space("receipt_effect_once", "effect_id"),
        ]


class SuccessTrace(models.Model):
    """Garde qui a fait quoi, même après la purge du reçu."""

    pk = models.CompositePrimaryKey("space_id", "effect_id")
    space = space()
    effect_id = models.UUIDField()
    operation = models.TextField()
    principal_id = models.UUIDField()
    recorded_at = models.DateTimeField()

    class Meta:
        db_table = "core_success_trace"
