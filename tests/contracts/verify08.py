"""Vérificateur du profil de laboratoire, sans moteur de calcul de secours."""
from datetime import date
import json
from pathlib import Path
import re
from types import SimpleNamespace
from uuid import UUID

ROOT = Path(__file__).resolve().parent
LIMIT = 65536
MAX = (1 << 63)-1

class ProtocolError(Exception):
    pass

def need(ok):
    if not ok:
        raise ProtocolError("BRIDGE_INVALID")

def bad(_):
    raise ProtocolError("BRIDGE_INVALID")

def integer(s):
    need(len(s) <= 19 and s.isascii() and s.isdigit())
    x = int(s)
    need(x <= MAX)
    return x

def token(s):
    need(type(s) is str and re.fullmatch(r"[!-~]{1,128}",s))

def pairs(items):
    need(len(items) <= 16)
    obj = {}
    for key,value in items:
        token(key)
        need(key not in obj and value is not None)
        if type(value) is str:
            token(value)
        obj[key] = value
    return obj

def load(raw):
    need(type(raw) is bytes and 0 < len(raw) <= LIMIT)
    try:
        text = raw.decode("utf-8")
        depth, quoted, escaped = 0, False, False
        for c in text:
            if escaped:
                escaped = False
            elif quoted and c == "\\":
                escaped = True
            elif c == '"':
                quoted = not quoted
            elif not quoted:
                need(c not in "[]")
                depth += (c == "{") - (c == "}")
                need(0 <= depth <= 8)
        obj = json.loads(text, object_pairs_hook=pairs, parse_int=integer,
                         parse_constant=bad, parse_float=bad)
    except (ValueError, RecursionError):
        raise ProtocolError("BRIDGE_INVALID") from None
    need(type(obj) is dict)
    return obj

def dump(obj):
    raw = json.dumps(obj, ensure_ascii=True, sort_keys=True,
                     allow_nan=False, separators=(",",":")).encode()
    load(raw)
    return raw

def fixture(name):
    return load((ROOT/(name+".json")).read_bytes())

INFO, INPUT, PLAN, ACCESS = map(fixture, ("info","input","plan","access"))

def compatible(module):
    try:
        need(dump(load(module.contract_info())) == dump(INFO))
        for name in INFO["operations"]:
            need(callable(getattr(module,name,None)))
    except Exception:
        raise ProtocolError("BRIDGE_UNAVAILABLE") from None
    return module

def fields(obj, names):
    need(type(obj) is dict and obj.keys() == set(names.split()))

def identifier(s):
    token(s)
    try:
        u = UUID(s)
    except ValueError:
        raise ProtocolError("BRIDGE_INVALID") from None
    need(str(u) == s and 0 < u.int < (1 << 128)-1)

def revision(n):
    need(type(n) is int and 1 <= n <= MAX)

def occurred(obj):
    need(type(obj) is dict)
    kind = obj.get("kind")
    if kind == "UNKNOWN":
        fields(obj,"kind")
        return
    need(kind in ("DAY","MONTH"))
    key = "date" if kind == "DAY" else "month"
    fields(obj,"kind "+key)
    value = obj[key]
    token(value)
    iso = value if key == "date" else value+"-01"
    need(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",iso))
    try:
        date.fromisoformat(iso)
    except ValueError:
        raise ProtocolError("BRIDGE_INVALID") from None

def checked_plan(req, raw):
    # Précondition du cas d'usage, req est construit à partir de faits protégés.
    out = load(raw)
    need(out.get("contract") == req["contract"] == "pik.correction.v1")
    if out.get("outcome") == "REJECTED":
        fields(out,"contract outcome code")
        need(out["code"] in ("STALE_REVISION","INVALID_SELECTION",
                              "NO_VALUE_CHANGE","REVISION_LIMIT"))
        return ("REJECTED",out["code"])
    fields(out,"contract outcome event_id base_revision_no next_revision_no "
               "selected_assertion_id occurrence resolve_case_id reason")
    need(out["outcome"] == "PLAN")
    b,a,d = req["current"],req["candidate"],req["decision"]
    for field in ("event_id","selected_assertion_id","resolve_case_id"):
        identifier(out[field])
    for n in (b["revision_no"],d["expected_revision_no"],
              out["base_revision_no"],out["next_revision_no"]):
        revision(n)
    need(b["revision_no"] == d["expected_revision_no"] == out["base_revision_no"])
    need(out["next_revision_no"] == b["revision_no"]+1)
    need(out["event_id"] == b["event_id"] == a["event_id"])
    need(b["predicate"] == a["predicate"] == "occurrence")
    need(a["assertion_id"] == d["selected_assertion_id"] == out["selected_assertion_id"])
    need(b["assertion_id"] != a["assertion_id"])
    need(out["resolve_case_id"] == d["case_id"])
    need(d["action"] == "ACCEPT_CANDIDATE")
    need(out["reason"] == d["reason"] == "SOURCE_REVIEW")
    for value in (out["occurrence"],b["value"],a["value"]):
        occurred(value)
    need(b["value"] != a["value"] == out["occurrence"])
    return ("PLAN",out)

def rejected(call):
    try:
        call()
    except ProtocolError:
        return
    raise AssertionError("UNEXPECTED_ACCEPT")

def run():
    # Les objets de test n'implémentent aucun calcul.
    def stub(info):
        obj = SimpleNamespace(contract_info=lambda:dump(info))
        for name in INFO["operations"]:
            setattr(obj,name,lambda raw:bad(raw))
        return obj
    compatible(stub(INFO))
    variants = [None,stub(dict(INFO,rules="v2")),stub(dict(INFO,max_bytes=True)),
                stub(dict(INFO,operations={})),stub(dict(INFO,extra="Y")),
                stub(dict(INFO,policy="unspecified")),stub(INFO)]
    del variants[-1].authorize
    for module in variants:
        rejected(lambda:compatible(module))
    print("Compatibilité, un témoin accepté et",len(variants),"incompatibilités refusées")

    class Other(bytes):
        pass
    nested = b'{"a":'*8+b'{}'+b'}'*8
    values = [b"",b"[]",b"\xff",b"{}{}",b"\xef\xbb\xbf{}",b'{"k":true,"k":false}',
              br'{"x":{"k":1,"\u006b":2}}',nested,b'{"a":"'+b"a"*129+b'"}',
              b'{"a":"\\ud800"}',b'{"a":[]}',b'{"a":null}',b'{"a":"a b"}',
              b'{"a":"\\u0000"}',b'{"a":-0}',b'{"a":-1}',b'{"a":1e0}',
              b'{"a":1.0}',b'{"a":NaN}',b'{"a":Infinity}',b'{"a":9223372036854775808}',
              b'{}'+b' '*(LIMIT-1),bytearray(b'{}'),Other(b'{}'),memoryview(b'{}'),"{}",
              json.dumps({str(i):1 for i in range(17)}).encode()]
    for raw in values:
        rejected(lambda:load(raw))
    need(load(b'{}'+b' '*(LIMIT-2)) == {})
    need(load(b'{"a":'*7+b'{}'+b'}'*7) is not None)
    need(load(dump({"v":MAX}))["v"] == MAX)
    print("Transport,",len(values),"formes refusées, bornes inclusives contrôlées")

    need(checked_plan(INPUT,dump(PLAN)) == ("PLAN",PLAN))
    edits = dict(contract="v2",outcome="WRITE",event_id=PLAN["resolve_case_id"],
                 base_revision_no=True,next_revision_no=2.0,
                 selected_assertion_id=INPUT["current"]["assertion_id"],
                 occurrence=INPUT["current"]["value"],resolve_case_id=PLAN["event_id"],
                 reason="OTHER")
    corrupt = [dict(PLAN,**{k:v}) for k,v in edits.items()]
    corrupt += [dict(PLAN,next_revision_no=3),dict(PLAN,sql="UPDATE"),
                dict(PLAN,next_revision_no="2"),
                dict(PLAN,occurrence={"kind":"DAY","date":"2026-02-29"}),
                dict(PLAN,outcome="REJECTED",code="NO_VALUE_CHANGE"),
                {"contract":INPUT["contract"],"outcome":"REJECTED","code":"OTHER"}]
    for obj in corrupt:
        rejected(lambda:checked_plan(INPUT,json.dumps(obj).encode()))
    denial = dict(contract=INPUT["contract"],outcome="REJECTED",code="STALE_REVISION")
    need(checked_plan(INPUT,dump(denial)) == ("REJECTED","STALE_REVISION"))
    print("Plan et refus reconnus,",len(corrupt),"réponses incohérentes arrêtées")

if __name__ == "__main__":
    run()
