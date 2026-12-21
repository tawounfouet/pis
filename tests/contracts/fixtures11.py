"""Entrées synthétiques du laboratoire. Aucun résultat calculé ici."""
from pathlib import Path
import csv
import json

ROOT = Path(__file__).resolve().parent
SIZES = {"D":12, "C":12, "A":24, "P":16}
OTHER = "b51fec7a-e100-41d9-b65d-b5af02ce3199"

def require(ok, label):
    if not ok:
        raise AssertionError(label)

def fixture(name):
    return json.loads((ROOT / (name+".json")).read_text(encoding="utf-8"))

def value(s):
    if s in ("", "?"):
        return {"kind":"UNKNOWN"}
    if len(s) == 7:
        return {"kind":"MONTH","month":s}
    return {"kind":"DAY","date":s}

def access(tag, x, y):
    q = fixture("access")
    t, g = q["target"], q["grant"]
    q["at"], g["end"] = int(x), int(y)
    if tag == "read_no_confirm":
        q["action"] = g["action"] = "timeline.read"
        q["confirmed"] = False
    elif tag != "write":
        changes = {
            "no_session":(q,"session_ok",False), "no_account":(q,"account_ok",False),
            "no_binding":(q,"binding_ok",False), "no_owner":(q,"role","OTHER"),
            "closed":(q,"space_ok",False), "ineligible":(t,"eligible",False),
            "inactive":(g,"active",False), "no_confirm":(q,"confirmed",False),
            "wrong_actor":(g,"actor",OTHER), "wrong_target_space":(t,"space_id",OTHER),
            "wrong_grant_space":(g,"space_id",OTHER), "wrong_event":(g,"event_id",OTHER),
            "wrong_action":(g,"action","timeline.read"),
            "wrong_purpose":(q,"purpose","OTHER"), "wrong_grant_purpose":(g,"purpose","OTHER")
        }
        obj, key, new = changes[tag]
        obj[key] = new
    return q

def selection(tag, x, y):
    q = fixture("input")
    b, a, d = q["current"], q["candidate"], q["decision"]
    b["revision_no"], d["expected_revision_no"] = int(x), int(y)
    if tag == "same_id":
        a["assertion_id"] = d["selected_assertion_id"] = b["assertion_id"]
    elif tag == "both_unknown":
        b["value"], a["value"] = value("?"), value("?")
    elif tag != "choose":
        changes = {
            "other_event":(a,"event_id",OTHER), "issued":(a,"predicate","issued_at"),
            "wrong_choice":(d,"selected_assertion_id",b["assertion_id"]),
            "wrong_action":(d,"action","DEFER"), "wrong_reason":(d,"reason","OTHER"),
            "same_value":(a,"value",b["value"].copy()),
            "from_unknown":(b,"value",value("?")), "to_month":(a,"value",value("2026-11"))
        }
        obj, key, new = changes[tag]
        obj[key] = new
    return q

def build(group, tag, x, y):
    if group == "D":
        v = value(x)
        require(v["kind"] == tag, "PRECISION")
        return "match_day", dict(contract="pik.match_day.v1",value=v,query=y)
    if group == "C":
        require(tag in ("same","issued","other_event"), "COMPARISON")
        event = fixture("input")["current"]["event_id"]
        left = dict(event_id=event,predicate="issued_at" if tag=="issued" else "occurrence",
                    value=value(x))
        right = dict(event_id=OTHER if tag=="other_event" else event,
                     predicate="occurrence",value=value(y))
        return "compare_assertions", dict(contract="pik.compare_assertions.v1",
                                         left=left,right=right)
    if group == "A":
        return "authorize", access(tag,x,y)
    require(group == "P", "FAMILY")
    return "plan_correction", selection(tag,x,y)

def cases():
    with (ROOT/"cases11.csv").open(newline="",encoding="utf-8") as src:
        head, *rows = csv.reader(src)
    require(head == ["id","variant","x","y","expected"], "HEADER")
    ids = [f"{g}{n:02}" for g,size in SIZES.items() for n in range(1,size+1)]
    require([r[0] for r in rows] == ids, "IDS")
    for key,tag,x,y,want in rows:
        name, query = build(key[0],tag,x,y)
        yield key,name,query,int(want) if want.isdigit() else want
