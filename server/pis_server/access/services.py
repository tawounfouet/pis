"""Contrôle des droits. Un refus ne dit jamais pourquoi."""

from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from django.contrib.auth import get_user_model
from django.db.models import Q

from pis_server.access.models import Grant, PersonalSpace, SpaceBinding
from pis_server.core.errors import Refusal


def space_of(principal_id: UUID) -> UUID:
    space_id = (
        SpaceBinding.objects.filter(principal_id=principal_id, status="ACTIVE")
        .values_list("space_id", flat=True)
        .first()
    )
    if space_id is None:
        raise Refusal("not_found")
    return space_id


def lock_space(space_id: UUID) -> None:
    """Met en file les écritures d'un même espace. À appeler avant toute autre lecture utile."""
    PersonalSpace.objects.select_for_update().get(pk=space_id)


def require(principal_id: UUID, space_id: UUID, actions: Iterable[str], now: datetime) -> None:
    """Vérifie compte, espace, propriétaire et droits à l'instant donné."""
    wanted = set(actions)
    active = (
        get_user_model().objects.filter(pk=principal_id, is_active=True).exists()
        and PersonalSpace.objects.filter(pk=space_id, status="ACTIVE").exists()
        and SpaceBinding.objects.filter(
            space_id=space_id, principal_id=principal_id, role="OWNER", status="ACTIVE"
        ).exists()
    )
    granted = set(
        Grant.objects.filter(
            Q(valid_until=None) | Q(valid_until__gt=now),
            space_id=space_id,
            principal_id=principal_id,
            action__in=wanted,
            purpose="PERSONAL",
            status="ACTIVE",
            valid_from__lte=now,
        ).values_list("action", flat=True)
    )
    if not active or granted != wanted:
        raise Refusal("not_found")
