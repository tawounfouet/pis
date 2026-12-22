"""Lecture stricte des demandes et traduction des refus."""

import json
from collections.abc import Mapping
from typing import Any
from uuid import UUID

from django.conf import settings
from django.db import OperationalError
from rest_framework import exceptions
from rest_framework.parsers import BaseParser
from rest_framework.response import Response

from pis_server.core.errors import Refusal
from pis_server.domain.correction import COUNTER_MAX


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("clé répétée")
    return result


def _no_float(text: str) -> None:
    raise ValueError(f"nombre refusé : {text}")


class StrictJSONParser(BaseParser):
    """JSON sans clé répétée ni nombre à virgule."""

    media_type = "application/json"

    def parse(self, stream, media_type=None, parser_context=None):
        limit = settings.DATA_UPLOAD_MAX_MEMORY_SIZE
        body = stream.read(limit + 1)
        if len(body) > limit:
            raise Refusal("invalid_request")
        try:
            return json.loads(
                body.decode("utf-8"),
                object_pairs_hook=_object,
                parse_float=_no_float,
                parse_constant=_no_float,
            )
        except (ValueError, RecursionError) as error:
            raise Refusal("invalid_request") from error


def exact_object(raw: object, *names: str) -> Mapping[str, Any]:
    """Objet qui possède ces champs et aucun autre."""
    if not isinstance(raw, dict) or set(raw) != set(names):
        raise Refusal("invalid_request")
    return raw


def literal(raw: object, expected: str) -> None:
    if raw != expected:
        raise Refusal("invalid_request")


def counter(raw: object) -> int:
    if type(raw) is not int or not 1 <= raw <= COUNTER_MAX:
        raise Refusal("invalid_request")
    return raw


def identifier(raw: object) -> UUID:
    try:
        if isinstance(raw, str) and str(value := UUID(raw)) == raw:
            return value
    except ValueError:
        pass
    raise Refusal("invalid_request")


def exception_handler(error: Exception, context: dict[str, Any]) -> Response | None:
    if isinstance(error, OperationalError):
        error = Refusal("service_unavailable")
    if isinstance(error, Refusal):
        code, status = error.code, error.status
    elif isinstance(error, (exceptions.NotAuthenticated, exceptions.AuthenticationFailed)):
        code, status = "session_required", 403
    elif isinstance(error, exceptions.APIException):
        status = error.status_code
        code = {403: "forbidden", 404: "not_found"}.get(status, "invalid_request")
    else:
        return None
    return Response({"error": code}, status=status)
