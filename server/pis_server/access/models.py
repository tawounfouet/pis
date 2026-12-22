from django.db import models
from django.db.models import F, Q

from pis_server.core.fields import in_space, one_of, pk, positive, space

ACTIONS = (
    "space.read", "space.close", "registry.read", "registry.write", "timeline.read", "timeline.write",
    "document.read", "document.write", "commitment.read", "commitment.write", "search.read",
    "export.create", "export.download", "resource.delete", "grant.revoke",
)  # fmt: skip


class PersonalSpace(models.Model):
    """Espace privé. Sa ligne sert de verrou à toutes les écritures de l'espace."""

    id = pk()
    status = models.TextField(default="ACTIVE")
    authorization_epoch = models.BigIntegerField(default=1)
    created_at = models.DateTimeField()

    class Meta:
        db_table = "access_personal_space"
        constraints = [
            one_of("space_status", "status", ("ACTIVE", "SUSPENDED", "CLOSING", "CLOSED")),
            positive("space_epoch", "authorization_epoch"),
        ]


class SpaceBinding(models.Model):
    id = pk()
    space = space()
    principal_id = models.UUIDField()
    role = models.TextField(default="OWNER")
    status = models.TextField(default="ACTIVE")
    created_at = models.DateTimeField()

    class Meta:
        db_table = "access_space_binding"
        constraints = [
            one_of("binding_role", "role", ("OWNER",)),
            one_of("binding_status", "status", ("ACTIVE", "REVOKED")),
            in_space("binding_in_space"),
            models.UniqueConstraint(
                name="one_owner_per_space", fields=["space"], condition=Q(status="ACTIVE")
            ),
            models.UniqueConstraint(
                name="one_space_per_account", fields=["principal_id"], condition=Q(status="ACTIVE")
            ),
        ]


class Grant(models.Model):
    """Droit valable pour tout l'espace, de valid_from inclus à valid_until exclu."""

    id = pk()
    space = space()
    principal_id = models.UUIDField()
    action = models.TextField()
    purpose = models.TextField(default="PERSONAL")
    resource_scope = models.TextField(default="SPACE")
    status = models.TextField(default="ACTIVE")
    valid_from = models.DateTimeField()
    valid_until = models.DateTimeField(null=True)
    granted_by = models.UUIDField()
    row_version = models.BigIntegerField(default=1)

    class Meta:
        db_table = "access_grant"
        constraints = [
            one_of("grant_action", "action", ACTIONS),
            one_of("grant_purpose", "purpose", ("PERSONAL",)),
            one_of("grant_scope", "resource_scope", ("SPACE",)),
            one_of("grant_status", "status", ("ACTIVE", "REVOKED")),
            positive("grant_version", "row_version"),
            in_space("grant_in_space"),
            models.CheckConstraint(
                name="grant_window", condition=Q(valid_until=None) | Q(valid_until__gt=F("valid_from"))
            ),
            models.UniqueConstraint(
                name="one_active_grant",
                fields=["space", "principal_id", "action", "purpose"],
                condition=Q(status="ACTIVE"),
            ),
        ]
