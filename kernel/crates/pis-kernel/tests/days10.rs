use pis_kernel::{match_day, Day, Occurrence};

fn day(s: &str) -> Day {
    let parts: Vec<_> = s.split('-').collect();
    assert_eq!(parts.len(), 3);
    Day::new(
        parts[0].parse().expect("year"),
        parts[1].parse().expect("month"),
        parts[2].parse().expect("day"),
    )
    .expect("fixture")
}

#[test]
fn shared_days() {
    let mut rows = include_str!("days10.csv").lines();
    assert_eq!(rows.next(), Some("id,kind,value,query,expected"));
    let mut count = 0;
    for line in rows {
        count += 1;
        let f: Vec<_> = line.split(',').collect();
        assert_eq!(f.len(), 5);
        assert_eq!(f[0], format!("D{count:02}"));
        let occurrence = match f[1] {
            "DAY" => Occurrence::Day(day(f[2])),
            "MONTH" => day(&format!("{}-01", f[2])).as_month(),
            "UNKNOWN" if f[2].is_empty() => Occurrence::Unknown,
            _ => panic!("fixture"),
        };
        assert_eq!(match_day(occurrence, day(f[3])), f[4], "{}", f[0]);
    }
    assert_eq!(count, 12);
}

#[test]
fn calendar_rejects_bad_inputs() {
    for (y, m, d) in [(0, 1, 1), (1900, 2, 29), (2026, 11, 31), (2026, 13, 1)] {
        assert!(matches!(Day::new(y, m, d), Err("INVALID_TEMPORAL")));
    }
}
