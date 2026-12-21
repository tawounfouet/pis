"""Adaptateur de laboratoire limité à MONTH. Le profil de référence vient du banc."""
from importlib import import_module, metadata
from importlib.machinery import ExtensionFileLoader
import json
from pathlib import Path
import sys
from types import ModuleType

from pis_application.contracts.calendar import Match, MonthQuery
from pis_application.ports.kernel import InvalidReply, KernelUnavailable

OPS = {"match_day", "compare_assertions", "authorize", "plan_correction"}


def _decode(raw: bytes) -> dict:
    def unique(pairs):
        entry = dict(pairs)
        if len(pairs) != len(entry):
            raise ValueError("DUPLICATE")
        return entry

    if type(raw) is not bytes or not 0 < len(raw) <= 65536:
        raise ValueError("FORMAT")
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    if type(value) is not dict:
        raise ValueError("OBJECT")
    return value


class _Calendar:
    def __init__(self, module: ModuleType):
        self._module = module

    def match_day(self, request: MonthQuery) -> Match:
        data = {
            "contract": "pik.match_day.v1",
            "value": {"kind": "MONTH", "month": f"{request.year:04d}-{request.month:02d}"},
            "query": request.query.isoformat(),
        }
        try:
            raw = self._module.match_day(json.dumps(data, separators=(",", ":")).encode())
            result = _decode(raw)
            if set(result) != {"contract", "outcome"} or result["contract"] != data["contract"]:
                raise ValueError("SHAPE")
            return Match(result["outcome"])
        except Exception:
            raise InvalidReply("BRIDGE_INVALID") from None


def activate(expected_info: bytes) -> _Calendar:
    try:
        expected = _decode(expected_info)
        dist = metadata.distribution("pis-native")
        if dist.version != expected["package_version"] or set(expected["operations"]) != OPS:
            raise ValueError("VERSION")
        owned = {Path(dist.locate_file(f)).resolve() for f in dist.files or ()}
        api = import_module("pis_native")
        ext = import_module("pis_native.pis_native")
        if not isinstance(ext.__spec__.loader, ExtensionFileLoader):
            raise ValueError("LOADER")
        public = OPS | {"contract_info"}
        for obj in (api, ext):
            path = Path(obj.__file__).resolve()
            if path not in owned or not path.is_relative_to(Path(sys.prefix).resolve()):
                raise ValueError("ORIGIN")
            names = {k for k in dir(obj) if not k.startswith("_") and callable(getattr(obj, k))}
            if names != public or any(getattr(obj, k) is not getattr(ext, k) for k in public):
                raise ValueError("EXPORTS")
        observed = _decode(api.contract_info())
        if json.dumps(observed, sort_keys=True, allow_nan=False) != json.dumps(expected, sort_keys=True):
            raise ValueError("CONTRACT")
        return _Calendar(api)
    except Exception:
        raise KernelUnavailable("BRIDGE_UNAVAILABLE") from None
