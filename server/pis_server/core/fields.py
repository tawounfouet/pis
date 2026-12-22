"""Briques communes aux modèles.

Les références entre objets sont des UUID simples. Les clés étrangères composites (space_id, ...)
qui les protègent sont écrites en SQL dans core/sql/integrity.sql, car Django ne sait pas les déclarer.
"""

import uuid
from collections.abc import Iterable

from django.db import models
from django.db.models import Q
from django.db.models.functions import Length, Trim

models.TextField.register_lookup(Length)
models.TextField.register_lookup(Trim)


def pk() -> models.UUIDField:
    return models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)


def space() -> models.ForeignKey:
    return models.ForeignKey(
        "access.PersonalSpace", on_delete=models.PROTECT, related_name="+", db_index=False
    )


def one_of(name: str, field: str, values: Iterable[str]) -> models.CheckConstraint:
    return models.CheckConstraint(name=name, condition=Q(**{f"{field}__in": list(values)}))


def positive(name: str, field: str) -> models.CheckConstraint:
    return models.CheckConstraint(name=name, condition=Q(**{f"{field}__gte": 1}))


def text_size(name: str, field: str, maximum: int) -> models.CheckConstraint:
    size = f"{field}__trim__length"
    return models.CheckConstraint(name=name, condition=Q(**{f"{size}__gte": 1, f"{size}__lte": maximum}))


def in_space(name: str, *fields: str) -> models.UniqueConstraint:
    """Unicité portée par l'espace, cible des clés étrangères composites."""
    return models.UniqueConstraint(name=name, fields=["space", *(fields or ("id",))])
