"""Lancer hors dépôt dans un venv neuf, en mode isolé."""
from datetime import date
from importlib.metadata import distribution
from importlib.util import find_spec
from pathlib import Path
import sys


def require(ok, label):
    if not ok:
        raise RuntimeError(label)


require(sys.prefix != sys.base_prefix and sys.flags.isolated, "VENV")
require(len(sys.argv) == 2 and sys.argv[1] in {"absent", "installed"}, "MODE")
dist = distribution("pis-runtime")
require(dist.version == "0.1.0" and not dist.requires, "RUNTIME_METADATA")
for name in ("django", "rest_framework", "fastapi", "sqlalchemy", "reference11", "candidates"):
    require(find_spec(name) is None, name)

from pis_application.contracts.calendar import Match, MonthQuery
from pis_application.ports.kernel import InvalidReply, KernelUnavailable
from pis_application.timeline.probe import probe
from pis_adapters.kernel.native import activate

owned = {Path(dist.locate_file(f)).resolve() for f in dist.files or ()}
for name, mod in tuple(sys.modules.items()):
    if name.partition(".")[0] in {"pis_application", "pis_adapters"}:
        path = Path(mod.__file__).resolve()
        require(path in owned and path.is_relative_to(Path(sys.prefix).resolve()), "RUNTIME_ORIGIN")
require("pis_native" not in sys.modules, "EARLY_IMPORT")


class Stub:
    def __init__(self, value):
        self.value = value
        self.calls = 0

    def match_day(self, request):
        self.calls += 1
        return self.value


q = MonthQuery(2026, 11, date(2026, 11, 12))
stub = Stub(Match.POSSIBLE)
require(probe(stub, q) is Match.POSSIBLE and stub.calls == 1, "INJECTION")
for bad in ("POSSIBLE", True, Match.EXACT, Match.UNKNOWN):
    try:
        probe(Stub(bad), q)
    except InvalidReply as exc:
        require(exc.args == ("BRIDGE_INVALID",), "INVALID_CODE")
    else:
        raise RuntimeError("INVALID_RESULT_ACCEPTED")

info = Path(__file__).with_name("info.json").read_bytes()
if sys.argv[1] == "absent":
    require(find_spec("pis_native") is None, "UNEXPECTED_NATIVE")
    try:
        activate(info)
    except KernelUnavailable as exc:
        require(exc.args == ("BRIDGE_UNAVAILABLE",), "UNAVAILABLE_CODE")
    else:
        raise RuntimeError("SILENT_FALLBACK")
    print("RUNTIME OK - import autonome, double, 4 rejets, BRIDGE_UNAVAILABLE")
else:
    require(not distribution("pis-native").requires, "NATIVE_REQUIRES")
    port = activate(info)
    require(probe(port, q) is Match.POSSIBLE, "D03")
    require(probe(port, MonthQuery(2026, 11, date(2026, 12, 1))) is Match.OUTSIDE, "D04")
    print("RUNTIME + NATIVE OK - D03 D04")
