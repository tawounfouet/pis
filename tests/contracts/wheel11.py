"""Deux modes disjoints. dry vérifie le comparateur, installed exige la roue."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import runpy
import sys

root = Path(__file__).resolve().parent
f = runpy.run_path(str(root/"fixtures11.py"))
g = runpy.run_path(str(root/"guard11.py"))
v = runpy.run_path(str(root/"verify08.py"))
need, dump, load = v["need"],v["dump"],v["load"]
ProtocolError = v["ProtocolError"]

def exports(obj):
    expected = {"contract_info",*v["INFO"]["operations"]}
    names = {k for k in dir(obj) if not k.startswith("_") and callable(getattr(obj,k))}
    need(names==expected)

def oracle(key,q,want):
    if key[0]=="P":
        if type(want) is str:
            return g["refused"](want)
        plan = f["fixture"]("plan")
        plan["base_revision_no"] = q["current"]["revision_no"]
        plan["next_revision_no"] = want
        if key=="P12":
            plan["occurrence"] = {"kind":"MONTH","month":"2026-11"}
        return plan
    if key[0]=="A":
        if want=="INVALID_WINDOW":
            return None
        return dict(contract="pik.access.v1",policy="owner.lab.v1",epoch=7,outcome=want)
    c = {"C":"pik.compare_assertions.v1","D":"pik.match_day.v1"}[key[0]]
    return dict(contract=c,outcome=want)

def compare(key,q,want,raw,error):
    expected = oracle(key,q,want)
    if expected is None:
        need(raw is None and type(error) is ValueError and error.args==("INVALID_WINDOW",))
        return
    need(error is None)
    out = load(raw)
    need(dump(out)==dump(expected))
    if key[0]=="A":
        check = g["read_path"](out,q,lambda request:True,lambda:"LOOKED_UP")
        need(check==("LOOKED_UP" if want=="ALLOW" else "DENIED"))
    if key[0]=="P":
        kind, data = v["checked_plan"](q,raw)
        if kind=="REJECTED":
            result = g["check_refusal"](out,q)
            need(result==("COUNTER_BLOCKED" if data=="REVISION_LIMIT" else data))
        else:
            need(kind=="PLAN" and type(want) is int)

def expect_failure(fn):
    try:
        fn()
    except ProtocolError as e:
        need(str(e)=="BRIDGE_INVALID")
        return
    raise AssertionError("MISSING_FAILURE")

def dry():
    # On injecte une sortie attendue puis une contradiction. Aucun moteur chargé.
    names = {k:lambda:None for k in v["INFO"]["operations"]}
    fake = SimpleNamespace(contract_info=lambda:dump(v["INFO"]),**names)
    exports(fake)
    fake.unlisted = lambda:None
    v["compatible"](fake)
    expect_failure(lambda:exports(fake))
    count = 0
    for key,name,q,want in f["cases"]():
        need(q["contract"]==v["INFO"]["operations"][name])
        need(dump(q)==dump(load(dump(q))))
        expected = oracle(key,q,want)
        if expected is None:
            compare(key,q,want,None,ValueError("INVALID_WINDOW"))
            raw, error = None,ValueError("UNRELATED")
        else:
            compare(key,q,want,dump(expected),None)
            bad = deepcopy(expected)
            if "base_revision_no" in bad:
                bad["base_revision_no"] = True
            elif "code" in bad:
                bad["code"] = "INVALID_SELECTION" if want!="INVALID_SELECTION" else "STALE_REVISION"
            elif "epoch" in bad:
                bad["epoch"] = 8
            else:
                bad["outcome"] = "UNRECOGNIZED"
            raw,error = dump(bad),None
        expect_failure(lambda:compare(key,q,want,raw,error))
        count += 1
    print("Comparateur seul,",count,"témoins admis et autant de contre-exemples rejetés")
    print("Sixième fonction publique détectée sur un double, aucune roue chargée")

def installed():
    n = runpy.run_path(str(root/"native08.py"))
    api = n["installed"]()
    for obj in (api,sys.modules["pis_native.pis_native"]):
        exports(obj)
    n["run"](api)
    count = 0
    for key,name,q,want in f["cases"]():
        data = dump(q)
        fn = getattr(api,name)
        try:
            raw = fn(data)
        except ValueError as exc:
            compare(key,q,want,None,exc)
        else:
            compare(key,q,want,raw,None)
        count += 1
    q = dict(contract="pik.match_day.v1",query="2026-11-12",
             value={"kind":"YEAR","year":"2026"})
    n["refused"](api.match_day,dump(q),ValueError,"UNSUPPORTED_KIND")
    for invalid in ("0000-01-01","1900-02-29","2026-11-31","2026-13-01"):
        q["value"] = {"kind":"DAY","date":invalid}
        n["refused"](api.match_day,dump(q),ValueError,"INVALID_TEMPORAL")
    q = f["fixture"]("access")
    n["refused"](api.authorize,dump(dict(q,policy="x")),ValueError,"UNSUPPORTED_POLICY")
    n["refused"](api.authorize,dump(dict(q,action="x")),ValueError,"UNSUPPORTED_ACTION")
    n["refused"](api.authorize,dump(dict(q,contract="x")),ValueError,"UNSUPPORTED_CONTRACT")
    print("N2, résultats natifs vérifiés pour",count,"cas, quatre dates invalides et quatre incompatibilités")

if __name__=="__main__":
    if sys.argv[1:]==["dry"]:
        dry()
    elif sys.argv[1:]==["installed"]:
        installed()
    else:
        raise SystemExit("USAGE wheel11.py dry | installed")
