use pis_kernel as k;
use serde_json::{json, Value as V};
use uuid::Uuid;

type R<T> = Result<T, &'static str>;

fn exact(v: &V, names: &str) -> R<()> {
    let o = v.as_object().ok_or("INVALID_INPUT")?;
    let mut fields = names.split_ascii_whitespace();
    if fields.clone().count() == o.len() && fields.all(|n| o.contains_key(n)) {
        Ok(())
    } else {
        Err("INVALID_INPUT")
    }
}

fn string(v: &V) -> R<&str> {
    v.as_str().ok_or("INVALID_INPUT")
}
fn flag(v: &V) -> R<bool> {
    v.as_bool().ok_or("INVALID_INPUT")
}
fn number(v: &V) -> R<i64> {
    v.as_i64().ok_or("INVALID_NUMBER")
}

fn id(v: &V) -> R<u128> {
    let s = string(v)?;
    let u = Uuid::parse_str(s).map_err(|_| "INVALID_ID")?;
    let n = u.as_u128();
    if n == 0 || n == u128::MAX || u.to_string() != s {
        return Err("INVALID_ID");
    }
    Ok(n)
}

fn date(v: &V, month: bool) -> R<k::Day> {
    let s = string(v)?;
    let size = if month { 7 } else { 10 };
    if s.len() != size
        || !s.is_ascii()
        || !s.bytes().enumerate().all(|(i, b)| {
            if i == 4 || i == 7 {
                b == b'-'
            } else {
                b.is_ascii_digit()
            }
        })
    {
        return Err("INVALID_TEMPORAL");
    }
    let y = s[..4].parse().map_err(|_| "INVALID_TEMPORAL")?;
    let m = s[5..7].parse().map_err(|_| "INVALID_TEMPORAL")?;
    let d = if month {
        1
    } else {
        s[8..].parse().map_err(|_| "INVALID_TEMPORAL")?
    };
    k::Day::new(y, m, d)
}

fn occurrence(v: &V) -> R<k::Occurrence> {
    match string(&v["kind"])? {
        "DAY" => {
            exact(v, "kind date")?;
            Ok(k::Occurrence::Day(date(&v["date"], false)?))
        }
        "MONTH" => {
            exact(v, "kind month")?;
            Ok(date(&v["month"], true)?.as_month())
        }
        "UNKNOWN" => {
            exact(v, "kind").map_err(|_| "INVALID_TEMPORAL")?;
            Ok(k::Occurrence::Unknown)
        }
        _ => Err("UNSUPPORTED_KIND"),
    }
}

fn claim(v: &V) -> R<k::Claim> {
    let predicate = match string(&v["predicate"])? {
        "occurrence" => k::Predicate::Occurrence,
        "issued_at" => k::Predicate::IssuedFixture,
        _ => return Err("INVALID_INPUT"),
    };
    Ok(k::Claim {
        event: k::EventId::try_from(id(&v["event_id"])?)?,
        predicate,
        value: occurrence(&v["value"])?,
    })
}

pub fn match_day(v: &V) -> R<V> {
    exact(v, "contract value query")?;
    let r = k::match_day(occurrence(&v["value"])?, date(&v["query"], false)?);
    Ok(json!({"contract":v["contract"], "outcome":r}))
}

pub fn compare_assertions(v: &V) -> R<V> {
    exact(v, "contract left right")?;
    for side in ["left", "right"] {
        exact(&v[side], "event_id predicate value")?;
    }
    let r = k::compare_assertions(&claim(&v["left"])?, &claim(&v["right"])?);
    Ok(json!({"contract":v["contract"], "outcome":r}))
}

fn action(v: &V) -> R<k::Action> {
    match string(v)? {
        "timeline.read" => Ok(k::Action::Read),
        "timeline.write" => Ok(k::Action::Write),
        _ => Err("UNSUPPORTED_ACTION"),
    }
}

pub fn authorize(v: &V) -> R<V> {
    exact(
        v,
        "contract policy epoch at principal_id space_id role account_ok session_ok
              binding_ok space_ok purpose action confirmed target grant",
    )?;
    let t = &v["target"];
    let g = &v["grant"];
    exact(t, "event_id space_id eligible")?;
    exact(
        g,
        "id actor space_id event_id action purpose active start end",
    )?;
    if string(&v["policy"])? != "owner.lab.v1" || number(&v["epoch"])? < 1 {
        return Err("UNSUPPORTED_POLICY");
    }
    id(&g["id"])?;
    let facts = k::Access {
        actor: k::PrincipalId::try_from(id(&v["principal_id"])?)?,
        grantee: k::PrincipalId::try_from(id(&g["actor"])?)?,
        space: k::SpaceId::try_from(id(&v["space_id"])?)?,
        target_space: k::SpaceId::try_from(id(&t["space_id"])?)?,
        grant_space: k::SpaceId::try_from(id(&g["space_id"])?)?,
        event: k::EventId::try_from(id(&t["event_id"])?)?,
        grant_event: k::EventId::try_from(id(&g["event_id"])?)?,
        action: action(&v["action"])?,
        granted: action(&g["action"])?,
        active: flag(&g["active"])?,
        session: flag(&v["session_ok"])?,
        account: flag(&v["account_ok"])?,
        binding: flag(&v["binding_ok"])?,
        owner: string(&v["role"])? == "OWNER",
        open: flag(&v["space_ok"])?,
        eligible: flag(&t["eligible"])?,
        confirmed: flag(&v["confirmed"])?,
        personal: string(&v["purpose"])? == "PERSONAL",
        personal_grant: string(&g["purpose"])? == "PERSONAL",
        start: number(&g["start"])?,
        end: number(&g["end"])?,
        at: number(&v["at"])?,
    };
    let verdict = if k::authorize(&facts)? {
        "ALLOW"
    } else {
        "DENY"
    };
    Ok(json!({"contract":v["contract"], "outcome":verdict,
              "policy":v["policy"], "epoch":v["epoch"]}))
}

pub fn plan_correction(v: &V) -> R<V> {
    exact(v, "contract current candidate decision")?;
    let (b, a, d) = (&v["current"], &v["candidate"], &v["decision"]);
    exact(b, "event_id revision_no assertion_id predicate value")?;
    exact(a, "event_id assertion_id predicate value source_record_id")?;
    exact(
        d,
        "expected_revision_no case_id action selected_assertion_id reason",
    )?;
    id(&a["source_record_id"])?;
    id(&d["case_id"])?;
    let s = k::Selection {
        before: claim(b)?,
        after: claim(a)?,
        old: k::AssertionId::try_from(id(&b["assertion_id"])?)?,
        proposed: k::AssertionId::try_from(id(&a["assertion_id"])?)?,
        chosen: k::AssertionId::try_from(id(&d["selected_assertion_id"])?)?,
        base: k::RevisionNo::try_from(number(&b["revision_no"])?)?,
        expected: k::RevisionNo::try_from(number(&d["expected_revision_no"])?)?,
        accept_candidate: string(&d["action"])? == "ACCEPT_CANDIDATE",
        source_review: string(&d["reason"])? == "SOURCE_REVIEW",
    };
    match k::plan_correction(&s) {
        Ok(next) => Ok(json!({
            "contract":v["contract"], "outcome":"PLAN", "event_id":b["event_id"],
            "base_revision_no":s.base.get(), "next_revision_no":next,
            "selected_assertion_id":a["assertion_id"], "occurrence":a["value"],
            "resolve_case_id":d["case_id"], "reason":d["reason"]
        })),
        Err(
            code @ ("STALE_REVISION" | "INVALID_SELECTION" | "NO_VALUE_CHANGE" | "REVISION_LIMIT"),
        ) => Ok(json!({"contract":v["contract"], "outcome":"REJECTED", "code":code})),
        Err(other) => Err(other),
    }
}
