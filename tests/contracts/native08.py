"""À exécuter hors sources dans l'environnement de la roue installée."""
from copy import deepcopy
from importlib import import_module, metadata
from importlib.machinery import ExtensionFileLoader
from pathlib import Path
import runpy
import sys

v = runpy.run_path(str(Path(__file__).with_name("verify08.py")))
need, load, dump = (v[k] for k in ("need","load","dump"))
req, plan, access = (v[k] for k in ("INPUT","PLAN","ACCESS"))

def installed():
    need(sys.flags.isolated and sys.implementation.name == "cpython")
    need(sys.version_info[:2] == (3,12) and sys.prefix != sys.base_prefix)
    dist = metadata.distribution("pis-native")
    need(dist.version == v["INFO"]["package_version"])
    owned = {Path(dist.locate_file(f)).resolve() for f in (dist.files or ())}
    api = import_module("pis_native")
    # Disposition du paquet pur Rust retenue pour cet essai maturin.
    ext = import_module("pis_native.pis_native")
    for obj in (api,ext):
        p = Path(obj.__file__).resolve()
        need(p in owned and p.is_relative_to(Path(sys.prefix).resolve()))
    need(isinstance(ext.__spec__.loader,ExtensionFileLoader))
    for name in ("contract_info",*v["INFO"]["operations"]):
        need(getattr(api,name) is getattr(ext,name))
    return v["compatible"](api)

def refused(fn, raw, expected, code):
    try:
        fn(raw)
    except Exception as exc:
        need(type(exc) is expected and str(exc) == code)
    else:
        raise AssertionError("UNEXPECTED_ACCEPT")

def run(n):
    def pair(method, query, outcome):
        obj = load(getattr(n,method)(dump(query)))
        need(obj == dict(contract=query["contract"],outcome=outcome))

    for value,expected in [(plan["occurrence"],"EXACT"),({"kind":"UNKNOWN"},"UNKNOWN"),
                           ({"kind":"MONTH","month":"2026-11"},"POSSIBLE"),
                           (req["current"]["value"],"OUTSIDE")]:
        q = dict(contract="pik.match_day.v1",query="2026-11-12",value=value)
        pair("match_day",q,expected)
    a = dict(event_id=plan["event_id"],predicate="occurrence",value=plan["occurrence"])
    for right,expected in [(a,"EQUAL"),(dict(a,predicate="issued_at"),"DISTINCT"),
            (dict(a,value={"kind":"UNKNOWN"}),"INDETERMINATE"),
            (dict(a,value={"kind":"MONTH","month":"2026-11"}),"COMPATIBLE"),
            (dict(a,value=req["current"]["value"]),"CONFLICT")]:
        q = dict(contract="pik.compare_assertions.v1",left=a,right=right)
        pair("compare_assertions",q,expected)
    for at,out in [(99,"DENY"),(100,"ALLOW"),(119,"ALLOW"),(120,"DENY"),(121,"DENY")]:
        obj = load(n.authorize(dump(dict(access,at=at))))
        need(dump(obj) == dump(dict(contract=access["contract"],policy=access["policy"],
                                   epoch=access["epoch"],outcome=out)))
    for patch in (dict(session_ok=False),dict(confirmed=False),
                  dict(grant=dict(access["grant"],actor=plan["event_id"]))):
        need(load(n.authorize(dump(dict(access,**patch))))["outcome"] == "DENY")
    bad = dict(access,grant=dict(access["grant"],end=100))
    refused(n.authorize,dump(bad),ValueError,"INVALID_WINDOW")
    raw = dump(req)
    need(v["checked_plan"](req,n.plan_correction(raw)) == ("PLAN",plan))
    need(n.plan_correction(raw.ljust(65536)) == n.plan_correction(raw))
    for code in ("STALE_REVISION","INVALID_SELECTION","NO_VALUE_CHANGE","REVISION_LIMIT"):
        x = deepcopy(req)
        if code == "STALE_REVISION":
            x["decision"]["expected_revision_no"] = 2
        if code == "INVALID_SELECTION":
            x["candidate"]["predicate"] = "issued_at"
        if code == "NO_VALUE_CHANGE":
            x["candidate"]["value"] = x["current"]["value"]
        if code == "REVISION_LIMIT":
            x["current"]["revision_no"] = x["decision"]["expected_revision_no"] = v["MAX"]
        need(v["checked_plan"](x,n.plan_correction(dump(x))) == ("REJECTED",code))
    for bad in (raw+b"{}",b"\xff",b'{"x":{"a":1,"\\u0061":2}}',raw.ljust(65537),
                raw.replace(b'"revision_no":1',b'"revision_no":1e0')):
        refused(n.plan_correction,bad,ValueError,"INVALID_INPUT")
    refused(n.plan_correction,raw.replace(b'"revision_no":1',b'"revision_no":true'),
            ValueError,"INVALID_NUMBER")
    class Derived(bytes):
        pass
    for wrong in ("{}",bytearray(raw),memoryview(raw),Derived(raw)):
        refused(n.plan_correction,wrong,TypeError,"EXPECTED_BYTES")
    print("Roue installée, cinq exports et vecteurs natifs vérifiés")

if __name__ == "__main__":
    run(installed())
