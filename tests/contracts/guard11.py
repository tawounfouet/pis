"""Contrôles sur objets déjà décodés et faits préalablement protégés."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import runpy

f = runpy.run_path(str(Path(__file__).with_name("fixtures11.py")))
need = f["require"]
MAX = (1 << 63)-1
CODES = ("STALE_REVISION","INVALID_SELECTION","NO_VALUE_CHANGE","REVISION_LIMIT")

def read_path(reply, query, current, lookup):
    # Simule uniquement la décision de consulter le reçu.
    if (type(reply) is not dict or set(reply)!={"contract","outcome","policy","epoch"}
        or reply["contract"]!=query["contract"] or query["contract"]!="pik.access.v1"
        or reply["policy"]!=query["policy"] or query["policy"]!="owner.lab.v1"
        or type(reply["epoch"]) is not int or type(query["epoch"]) is not int
        or not 1<=query["epoch"]<=MAX or reply["epoch"]!=query["epoch"]
        or type(reply["outcome"]) is not str):
        return "BRIDGE_INVALID"
    if reply["outcome"]=="DENY":
        return "DENIED"
    if reply["outcome"]!="ALLOW":
        return "BRIDGE_INVALID"
    if current(query) is not True:
        return "RECHECK_REQUIRED"
    return lookup()

def check_refusal(reply, query):
    # Aucune fabrication de plan. La demande est déjà valide, typée et résolue.
    if (type(reply) is not dict or set(reply)!={"contract","outcome","code"}
        or reply["contract"]!=query["contract"] or query["contract"]!="pik.correction.v1"
        or reply["outcome"]!="REJECTED" or type(reply["code"]) is not str
        or reply["code"] not in CODES):
        return "BRIDGE_INVALID"
    b,a,d = query["current"],query["candidate"],query["decision"]
    for n in (b["revision_no"],d["expected_revision_no"]):
        if type(n) is not int or not 1<=n<=MAX:
            return "BRIDGE_INVALID"
    if b["revision_no"]!=d["expected_revision_no"]:
        reason = "STALE_REVISION"
    elif (a["event_id"]!=b["event_id"] or b["predicate"]!="occurrence"
          or a["predicate"]!="occurrence" or a["assertion_id"]==b["assertion_id"]
          or a["assertion_id"]!=d["selected_assertion_id"]
          or d["action"]!="ACCEPT_CANDIDATE" or d["reason"]!="SOURCE_REVIEW"):
        reason = "INVALID_SELECTION"
    elif a["value"]==b["value"]:
        reason = "NO_VALUE_CHANGE"
    elif b["revision_no"]==MAX:
        reason = "REVISION_LIMIT"
    else:
        return "BRIDGE_INVALID"
    if reply["code"]!=reason:
        return "BRIDGE_INVALID"
    return "COUNTER_BLOCKED" if reason=="REVISION_LIMIT" else reason

def refused(code):
    return dict(contract="pik.correction.v1",outcome="REJECTED",code=code)

def probe_refusals():
    # Valeurs littérales fixées pour l'ordre des quatre indicateurs ci-dessous.
    expected = [None,"REVISION_LIMIT","NO_VALUE_CHANGE","NO_VALUE_CHANGE",
                *["INVALID_SELECTION"]*4,*["STALE_REVISION"]*8]
    accepted = 0
    for i,(stale,invalid,same,full) in enumerate(product((False,True),repeat=4)):
        n = MAX if full else 1
        req = f["selection"]("wrong_choice" if invalid else "choose",n,2 if stale else n)
        if same:
            req["candidate"]["value"] = deepcopy(req["current"]["value"])
        for code in CODES:
            result = check_refusal(refused(code),req)
            want = "BRIDGE_INVALID"
            if code == expected[i]:
                want = "COUNTER_BLOCKED" if code=="REVISION_LIMIT" else code
                accepted += 1
            need(result == want,(i,code))
    need(accepted==15,"TOTAL")
    print("64 combinaisons de faits et de refus, 15 justifiées, 49 contradictions bloquées")
    for n,goal in ((1,"BRIDGE_INVALID"),(MAX,"COUNTER_BLOCKED")):
        actual = check_refusal(refused("REVISION_LIMIT"),f["selection"]("choose",n,n))
        need(actual==goal,"LIMIT")
        print("REVISION_LIMIT",n,actual)

def probe_access():
    q = f["fixture"]("access")
    # Avec epoch 1, le booléen True survivrait à une comparaison permissive.
    q["epoch"] = 1
    allowed = dict(contract=q["contract"],epoch=1,policy=q["policy"],outcome="ALLOW")
    bad = [dict(allowed,**patch) for patch in (
        dict(outcome="UNRECOGNIZED"),dict(outcome=True),dict(epoch=True),dict(epoch=2),
        dict(epoch=1.0),dict(policy="other"),dict(contract="other"),dict(extra=1))]
    bad.extend([None,"ALLOW",{},{"outcome":"ALLOW"}])
    calls = []
    def lookup():
        calls.append("receipt")
        return "LOOKED_UP"
    # Double de la relecture par le propriétaire. Autres dépendances fixes.
    now, epoch = 119, 1
    def current(request):
        return (request["epoch"]==epoch
                and request["grant"]["start"]<=now<request["grant"]["end"])
    for row in bad:
        need(read_path(row,q,current,lookup)=="BRIDGE_INVALID" and not calls,"INVALID")
    denied = dict(allowed,outcome="DENY")
    need(read_path(denied,q,current,lookup)=="DENIED" and not calls,"DENY")
    for now,epoch in ((120,1),(119,2)):
        need(read_path(allowed,q,current,lookup)=="RECHECK_REQUIRED" and not calls,"STALE")
    now, epoch = 119, 1
    need(read_path(allowed,q,current,lookup)=="LOOKED_UP" and calls==["receipt"],"ALLOW")
    print("12 retours invalides, 1 refus et 2 avis périmés sans lecture, 1 lecture autorisée")

if __name__=="__main__":
    probe_refusals()
    probe_access()
