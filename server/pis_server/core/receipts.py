"""Reconnaissance d'une commande déjà réussie."""

import json
from datetime import datetime, timedelta
from uuid import UUID

from django.conf import settings
from django.utils.crypto import constant_time_compare, salted_hmac

from pis_server.core.errors import Refusal
from pis_server.core.models import CommandReceipt, SuccessTrace

COMPARISON_VERSION = 1


def token(intent: dict[str, object]) -> str:
    """Empreinte protégée de l'intention. Le contenu de la demande n'est pas conservé."""
    text = json.dumps(intent, sort_keys=True, separators=(",", ":"), default=str)
    return salted_hmac(
        "pis.receipt.v1", text, secret=settings.PIS_RECEIPT_KEY, algorithm="sha256"
    ).hexdigest()


def find(
    space_id: UUID,
    principal_id: UUID,
    operation: str,
    command_id: UUID,
    intent: dict[str, object],
    now: datetime,
) -> CommandReceipt | None:
    receipt = CommandReceipt.objects.filter(
        space_id=space_id, principal_id=principal_id, operation=operation, command_id=command_id
    ).first()
    if receipt is None:
        return None
    if receipt.expires_at <= now or receipt.comparison_version != COMPARISON_VERSION:
        raise Refusal("reconciliation_required")
    if not constant_time_compare(receipt.comparison_token, token(intent)):
        raise Refusal("command_conflict")
    return receipt


def record(
    space_id: UUID,
    principal_id: UUID,
    operation: str,
    command_id: UUID,
    intent: dict[str, object],
    *,
    effect_id: UUID,
    target_id: UUID,
    applied_version: int,
    now: datetime,
) -> None:
    CommandReceipt.objects.create(
        space_id=space_id,
        principal_id=principal_id,
        operation=operation,
        command_id=command_id,
        comparison_version=COMPARISON_VERSION,
        comparison_token=token(intent),
        effect_id=effect_id,
        target_id=target_id,
        applied_version=applied_version,
        expires_at=now + timedelta(days=settings.PIS_RECEIPT_DAYS),
    )
    SuccessTrace.objects.create(
        space_id=space_id,
        effect_id=effect_id,
        operation=operation,
        principal_id=principal_id,
        recorded_at=now,
    )
