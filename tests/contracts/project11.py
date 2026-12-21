"""Projection des jeux vers Python ou écriture de tests Rust à attentes fixes."""
from pathlib import Path
from datetime import date
from uuid import UUID
from importlib.util import spec_from_file_location, module_from_spec
import re
import sys

def local(name):
    spec = spec_from_file_location(name, Path(__file__).with_name(name+".py"))
    mod = module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

f = local("fixtures11")
r = local("reference11")

def ident(s):
    u = UUID(s)
    f.require(str(u)==s and 0<u.int<2**128-1,"UUID")
    return u.int

def val(obj):
    if obj["kind"] == "DAY":
        return date.fromisoformat(obj["date"])
    if obj["kind"] == "MONTH":
        return r.Month(*map(int,obj["month"].split("-")))
    f.require(obj == {"kind":"UNKNOWN"},"UNKNOWN")
    return r.Unknown()

def claim(x):
    f.require(x["predicate"] in ("occurrence","issued_at"),"PREDICATE")
    return r.Claim(r.EventId(ident(x["event_id"])),x["predicate"],val(x["value"]))

def scope(user,space,event,act):
    return r.Scope(r.PrincipalId(ident(user)),r.SpaceId(ident(space)),r.EventId(ident(event)),
                   {"timeline.read":"read","timeline.write":"write"}[act])

def arguments(name,q):
    if name == "match_day":
        return val(q["value"]),date.fromisoformat(q["query"])
    if name == "compare_assertions":
        return claim(q["left"]),claim(q["right"])
    if name == "authorize":
        t,g = q["target"],q["grant"]
        return (r.Access(
            scope(q["principal_id"],q["space_id"],t["event_id"],q["action"]),
            scope(g["actor"],g["space_id"],g["event_id"],g["action"]),
            r.SpaceId(ident(t["space_id"])),g["active"],q["session_ok"],q["account_ok"],
            q["binding_ok"],q["role"]=="OWNER",q["space_ok"],t["eligible"],q["confirmed"],
            q["purpose"]=="PERSONAL",g["purpose"]=="PERSONAL",g["start"],g["end"],q["at"]),)
    f.require(name=="plan_correction","METHOD")
    b,a,d = q["current"],q["candidate"],q["decision"]
    return (r.Selection(claim(b),claim(a),r.AssertionId(ident(b["assertion_id"])),
            r.AssertionId(ident(a["assertion_id"])),r.AssertionId(ident(d["selected_assertion_id"])),
            b["revision_no"],d["expected_revision_no"],d["action"]=="ACCEPT_CANDIDATE",
            d["reason"]=="SOURCE_REVIEW"),)

def test_python():
    for key,name,q,want in f.cases():
        args = arguments(name,q)
        got = getattr(r,name)(*args)
        f.require(type(got) is type(want) and got==want,key)
        if name=="compare_assertions":
            f.require(r.compare_assertions(*reversed(args))==want,key+"_SWAP")
    print("Python, 64 attendus vérifiés, 12 comparaisons inversées vérifiées")
    for invalid in ("0000-01-01","1900-02-29","2026-11-31","2026-13-01"):
        try:
            val(f.value(invalid))
        except ValueError:
            continue
        raise AssertionError(invalid)
    print("Projection Python, quatre jours invalides refusés")
    # Oracle fini indépendant. E égal, C conflit, P compatible, I indéterminé.
    values = ("2026-11-11","2026-11-12","2026-11","2025-11","?")
    matrix = ("ECPCI","CEPCI","PPECI","CCCEI","IIIII")
    codes = dict(E="EQUAL",C="CONFLICT",P="COMPATIBLE",I="INDETERMINATE")
    for i,x in enumerate(values):
        for j,y in enumerate(values):
            name,q = f.build("C","same",x,y)
            f.require(r.compare_assertions(*arguments(name,q))==codes[matrix[i][j]],(i,j))
    print("Python, matrice de 25 couples de précisions vérifiée")

def number(n):
    f.require(type(n) is int and n>=0,"INTEGER")
    return str(n)

def rid(kind,n):
    return f'{kind}::try_from({number(n)}_u128).expect("id")'

def day(d):
    return f'Day::new({d.year}, {d.month}, {d.day}).expect("day")'

def occurrence(v):
    if isinstance(v,r.Unknown):
        return "Occurrence::Unknown"
    if isinstance(v,r.Month):
        return day(date(v.year,v.month,1))+".as_month()"
    return "Occurrence::Day("+day(v)+")"

def rust_claim(c):
    pred = {"occurrence":"Occurrence","issued_at":"IssuedFixture"}[c.predicate]
    return "Claim { event: "+rid("EventId",c.event)+", predicate: Predicate::"+pred+", value: "+occurrence(c.value)+" }"

def flag(x):
    f.require(type(x) is bool,"FLAG")
    return "true" if x else "false"

def rust_access(a):
    t,g = a.request,a.grant
    actions = {"write":"Action::Write","read":"Action::Read"}
    fields = dict(actor=rid("PrincipalId",t.actor),grantee=rid("PrincipalId",g.actor),
                  space=rid("SpaceId",t.space),target_space=rid("SpaceId",a.target_space),
                  grant_space=rid("SpaceId",g.space),event=rid("EventId",t.event),
                  grant_event=rid("EventId",g.event),action=actions[t.action],
                  granted=actions[g.action],open=flag(a.opened),
                  start=number(a.start),end=number(a.end),at=number(a.at))
    for k in "active session account binding owner eligible confirmed personal personal_grant".split():
        fields[k] = flag(getattr(a,k))
    return "Access { "+", ".join(k+": "+v for k,v in fields.items())+" }"

def rust_selection(s):
    def rev(n):
        return 'RevisionNo::try_from('+number(n)+'_i64).expect("rev")'
    fields = dict(before=rust_claim(s.before),after=rust_claim(s.after),
                  old=rid("AssertionId",s.old),proposed=rid("AssertionId",s.proposed),
                  chosen=rid("AssertionId",s.chosen),base=rev(s.base),expected=rev(s.expected),
                  accept_candidate=flag(s.accept_candidate),source_review=flag(s.source_review))
    return "Selection { "+", ".join(k+": "+v for k,v in fields.items())+" }"

def statement(key,args,want):
    if type(want) is str:
        f.require(re.fullmatch("[A-Z_]+",want),key)
        expected = '"'+want+'"'
    else:
        expected = number(want)+"_i64"
    if key[0]=="D":
        expr = "match_day("+occurrence(args[0])+", "+day(args[1])+")"
    elif key[0]=="C":
        expr = "compare_assertions(&"+rust_claim(args[0])+", &"+rust_claim(args[1])+")"
    elif key[0]=="A":
        expr = "authorize(&"+rust_access(args[0])+")"
        expected = {"ALLOW":"Ok(true)","DENY":"Ok(false)",
                    "INVALID_WINDOW":'Err("INVALID_WINDOW")'}[want]
    else:
        expr = "plan_correction(&"+rust_selection(args[0])+")"
        expected = ("Ok(" if type(want) is int else "Err(")+expected+")"
    return f'#[test]\nfn case_{key.lower()}() {{ assert_eq!({expr}, {expected}); }}\n'

def generate(dest):
    tests = [statement(key,arguments(name,q),want) for key,name,q,want in f.cases()]
    with dest.open("x",encoding="utf-8",newline="\n") as out:
        out.write("use pis_kernel::*;\n\n"+"\n".join(tests))
    print(len(tests),"tests Rust écrits, aucune compilation effectuée")

if __name__=="__main__":
    if sys.argv[1:]==["python"]:
        test_python()
    elif len(sys.argv)==3 and sys.argv[1]=="generate":
        generate(Path(sys.argv[2]))
    else:
        raise SystemExit("USAGE project11.py python | generate fichier.rs")
