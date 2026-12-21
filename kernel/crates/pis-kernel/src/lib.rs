#![forbid(unsafe_code)]

pub type Checked<T> = Result<T, &'static str>;

#[derive(Clone, Copy, PartialEq, Eq)]
pub struct Day(u16, u8, u8);

#[derive(Clone, Copy, PartialEq, Eq)]
pub struct YearMonth(u16, u8);

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Occurrence {
    Day(Day),
    Month(YearMonth),
    Unknown,
}

impl Day {
    pub fn new(year: u16, month: u8, day: u8) -> Checked<Self> {
        let leap =
            year.is_multiple_of(4) && (!year.is_multiple_of(100) || year.is_multiple_of(400));
        let last = match month {
            2 if leap => 29,
            2 => 28,
            4 | 6 | 9 | 11 => 30,
            1..=12 => 31,
            _ => 0,
        };
        if !(1..=9999).contains(&year) || day == 0 || day > last {
            return Err("INVALID_TEMPORAL");
        }
        Ok(Self(year, month, day))
    }

    pub fn as_month(self) -> Occurrence {
        Occurrence::Month(YearMonth(self.0, self.1))
    }
}

pub fn match_day(value: Occurrence, query: Day) -> &'static str {
    match value {
        Occurrence::Unknown => "UNKNOWN",
        Occurrence::Day(d) => {
            if d == query {
                "EXACT"
            } else {
                "OUTSIDE"
            }
        }
        Occurrence::Month(m) => {
            if m == YearMonth(query.0, query.1) {
                "POSSIBLE"
            } else {
                "OUTSIDE"
            }
        }
    }
}

macro_rules! identity {
    ($name:ident) => {
        #[derive(Clone, Copy, PartialEq, Eq)]
        pub struct $name(u128);
        impl TryFrom<u128> for $name {
            type Error = &'static str;
            fn try_from(n: u128) -> Checked<Self> {
                if n == 0 || n == u128::MAX {
                    Err("INVALID_ID")
                } else {
                    Ok(Self(n))
                }
            }
        }
    };
}

identity!(EventId);
identity!(AssertionId);
identity!(PrincipalId);
identity!(SpaceId);

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Predicate {
    Occurrence,
    IssuedFixture,
}

pub struct Claim {
    pub event: EventId,
    pub predicate: Predicate,
    pub value: Occurrence,
}

pub fn compare_assertions(a: &Claim, b: &Claim) -> &'static str {
    use Occurrence::*;
    if a.event != b.event || a.predicate != b.predicate {
        return "DISTINCT";
    }
    match (a.value, b.value) {
        (Unknown, _) | (_, Unknown) => "INDETERMINATE",
        (Day(d), Day(e)) => {
            if d == e {
                "EQUAL"
            } else {
                "CONFLICT"
            }
        }
        (Month(m), Month(n)) => {
            if m == n {
                "EQUAL"
            } else {
                "CONFLICT"
            }
        }
        (Day(d), Month(m)) | (Month(m), Day(d)) => {
            if YearMonth(d.0, d.1) == m {
                "COMPATIBLE"
            } else {
                "CONFLICT"
            }
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Action {
    Read,
    Write,
}

pub struct Access {
    pub actor: PrincipalId,
    pub grantee: PrincipalId,
    pub space: SpaceId,
    pub target_space: SpaceId,
    pub grant_space: SpaceId,
    pub event: EventId,
    pub grant_event: EventId,
    pub action: Action,
    pub granted: Action,
    pub active: bool,
    pub session: bool,
    pub account: bool,
    pub binding: bool,
    pub owner: bool,
    pub open: bool,
    pub eligible: bool,
    pub confirmed: bool,
    pub personal: bool,
    pub personal_grant: bool,
    pub start: i64,
    pub end: i64,
    pub at: i64,
}

pub fn authorize(f: &Access) -> Checked<bool> {
    if f.end <= f.start {
        return Err("INVALID_WINDOW");
    }
    Ok(f.actor == f.grantee
        && f.space == f.target_space
        && f.space == f.grant_space
        && f.event == f.grant_event
        && f.action == f.granted
        && f.active
        && f.session
        && f.account
        && f.binding
        && f.owner
        && f.open
        && f.eligible
        && f.personal
        && f.personal_grant
        && (f.action == Action::Read || f.confirmed)
        && f.start <= f.at
        && f.at < f.end)
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub struct RevisionNo(i64);

impl TryFrom<i64> for RevisionNo {
    type Error = &'static str;
    fn try_from(n: i64) -> Checked<Self> {
        if n > 0 {
            Ok(Self(n))
        } else {
            Err("INVALID_REVISION")
        }
    }
}

impl RevisionNo {
    pub fn get(self) -> i64 {
        self.0
    }
}

pub struct Selection {
    pub before: Claim,
    pub after: Claim,
    pub old: AssertionId,
    pub proposed: AssertionId,
    pub chosen: AssertionId,
    pub base: RevisionNo,
    pub expected: RevisionNo,
    pub accept_candidate: bool,
    pub source_review: bool,
}

pub fn plan_correction(s: &Selection) -> Checked<i64> {
    if s.base != s.expected {
        return Err("STALE_REVISION");
    }
    if s.before.event != s.after.event
        || s.before.predicate != Predicate::Occurrence
        || s.after.predicate != Predicate::Occurrence
        || s.old == s.proposed
        || s.chosen != s.proposed
        || !s.accept_candidate
        || !s.source_review
    {
        return Err("INVALID_SELECTION");
    }
    if s.before.value == s.after.value {
        return Err("NO_VALUE_CHANGE");
    }
    s.base.get().checked_add(1).ok_or("REVISION_LIMIT")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn calendar() {
        assert!(Day::new(1900, 2, 29).is_err());
        assert!(RevisionNo::try_from(0).is_err());
        assert!(EventId::try_from(u128::MAX).is_err());
        assert!(Day::new(2026, 11, 0).is_err());
        let d = Day::new(2000, 2, 29).expect("fixture");
        assert_eq!(match_day(d.as_month(), d), "POSSIBLE");
        assert_eq!(match_day(Occurrence::Unknown, d), "UNKNOWN");
    }

    #[test]
    fn selection_is_not_comparison() {
        let claim = |value| Claim {
            event: EventId(1),
            predicate: Predicate::Occurrence,
            value,
        };
        let mut s = Selection {
            before: claim(Occurrence::Unknown),
            after: claim(Occurrence::Unknown),
            old: AssertionId(2),
            proposed: AssertionId(3),
            chosen: AssertionId(3),
            base: RevisionNo(1),
            expected: RevisionNo(1),
            accept_candidate: true,
            source_review: true,
        };
        assert_eq!(compare_assertions(&s.before, &s.after), "INDETERMINATE");
        assert_eq!(plan_correction(&s), Err("NO_VALUE_CHANGE"));
        s.after.value = Occurrence::Day(Day::new(2026, 11, 12).expect("fixture"));
        assert_eq!(plan_correction(&s), Ok(2));
        s.expected = RevisionNo(2);
        assert_eq!(plan_correction(&s), Err("STALE_REVISION"));
        s.base = RevisionNo(i64::MAX);
        s.expected = RevisionNo(i64::MAX);
        assert_eq!(plan_correction(&s), Err("REVISION_LIMIT"));
    }
}
