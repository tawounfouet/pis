from django.db import models
from django.db.models import F, Q

from pis_server.core.fields import in_space, one_of, pk, positive, space, text_size


class Person(models.Model):
    """Personne locale. Les homonymes sont permis et aucun compte n'en découle."""

    id = pk()
    space = space()
    display_name = models.TextField()
    status = models.TextField(default="ACTIVE")
    provenance_ref = models.UUIDField(null=True)
    row_version = models.BigIntegerField(default=1)
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()

    class Meta:
        db_table = "registry_person"
        constraints = [
            text_size("person_name_size", "display_name", 160),
            one_of("person_status", "status", ("ACTIVE", "ARCHIVED")),
            positive("person_version", "row_version"),
            in_space("person_in_space"),
            models.CheckConstraint(name="person_dates", condition=Q(updated_at__gte=F("created_at"))),
        ]


class PrimaryPersonBinding(models.Model):
    space = models.OneToOneField(
        "access.PersonalSpace", primary_key=True, on_delete=models.PROTECT, related_name="+"
    )
    person_id = models.UUIDField()
    created_at = models.DateTimeField()
    created_by = models.UUIDField()

    class Meta:
        db_table = "registry_primary_person_binding"


class LifeContext(models.Model):
    """Contexte d'une personne. Le clôturer n'invente pas de date de fin."""

    id = pk()
    space = space()
    person_id = models.UUIDField()
    kind_code = models.TextField()
    kind_version = models.TextField()
    label = models.TextField()
    status = models.TextField(default="ACTIVE")
    period = models.JSONField(null=True)  # forme contrôlée par pis_period_ok()
    provenance_ref = models.UUIDField(null=True)
    row_version = models.BigIntegerField(default=1)
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()

    class Meta:
        db_table = "registry_life_context"
        constraints = [
            one_of("context_kind", "kind_code", ("FORMATION", "OTHER")),
            text_size("context_label_size", "label", 200),
            one_of("context_status", "status", ("ACTIVE", "CLOSED", "ARCHIVED")),
            positive("context_version", "row_version"),
            in_space("context_in_space"),
            in_space("context_of_person", "id", "person_id"),
            models.CheckConstraint(name="context_dates", condition=Q(updated_at__gte=F("created_at"))),
        ]
