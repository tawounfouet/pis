use serde::de::{self, DeserializeSeed, MapAccess, Visitor};
use serde_json::{Map, Value};
use std::fmt;

pub const MAX: usize = 65_536;
struct Read(usize);

fn token(s: &str) -> bool {
    (1..=128).contains(&s.len()) && s.bytes().all(|b| b.is_ascii_graphic())
}

impl<'de> DeserializeSeed<'de> for Read {
    type Value = Value;
    fn deserialize<D: de::Deserializer<'de>>(self, d: D) -> Result<Value, D::Error> {
        d.deserialize_any(self)
    }
}

impl<'de> Visitor<'de> for Read {
    type Value = Value;
    fn expecting(&self, out: &mut fmt::Formatter<'_>) -> fmt::Result {
        out.write_str("PIK_INPUT")
    }

    fn visit_map<M: MapAccess<'de>>(self, mut m: M) -> Result<Value, M::Error> {
        if self.0 >= 8 {
            return Err(de::Error::custom("DEPTH"));
        }
        let mut obj = Map::new();
        while let Some(k) = m.next_key::<String>()? {
            if !token(&k) || obj.len() >= 16 || obj.contains_key(&k) {
                return Err(de::Error::custom("FIELD"));
            }
            obj.insert(k, m.next_value_seed(Read(self.0 + 1))?);
        }
        Ok(Value::Object(obj))
    }

    fn visit_bool<E: de::Error>(self, b: bool) -> Result<Value, E> {
        Ok(Value::Bool(b))
    }

    fn visit_str<E: de::Error>(self, s: &str) -> Result<Value, E> {
        if !token(s) {
            return Err(E::custom("TOKEN"));
        }
        Ok(Value::String(s.to_owned()))
    }

    fn visit_u64<E: de::Error>(self, n: u64) -> Result<Value, E> {
        let v = i64::try_from(n).map_err(|_| E::custom("RANGE"))?;
        Ok(Value::from(v))
    }
}

pub fn decode(bytes: &[u8]) -> Option<Value> {
    if bytes.is_empty() || bytes.len() > MAX {
        return None;
    }
    let mut d = serde_json::Deserializer::from_slice(bytes);
    let obj = Read(0).deserialize(&mut d).ok()?;
    d.end().ok()?;
    obj.is_object().then_some(obj)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn refuses_ambiguous_values() {
        for token in [
            "null",
            "[]",
            "1.5",
            "1e0",
            "-1",
            "-0",
            "9223372036854775808",
        ] {
            let raw = format!(r#"{{"k":{token}}}"#);
            assert!(decode(raw.as_bytes()).is_none());
        }
        assert!(decode(br#"{"a":{"k":1,"\u006b":1}}"#).is_none());
        assert!(decode(b"{}{}").is_none());
        assert!(decode(br#"{"n":1,"ok":true}"#).is_some());
    }
}

#[cfg(test)]
mod boundaries11 {
    use super::decode;

    #[test]
    fn exact_bytes() {
        let mut raw = b"{}".to_vec();
        raw.resize(65_536, b' ');
        assert!(decode(&raw).is_some());
        raw.push(b' ');
        assert!(decode(&raw).is_none());
    }

    #[test]
    fn nesting() {
        for n in [8, 9] {
            let mut raw = r#"{"text":"a{b}"}"#.to_string();
            for _ in 1..n {
                raw = format!(r#"{{"k":{raw}}}"#);
            }
            assert_eq!(decode(raw.as_bytes()).is_some(), n == 8);
        }
    }

    #[test]
    fn field_count() {
        for n in [16, 17] {
            let body = (0..n)
                .map(|i| format!(r#""k{i}":0"#))
                .collect::<Vec<_>>()
                .join(",");
            let raw = format!("{{{body}}}");
            assert_eq!(decode(raw.as_bytes()).is_some(), n == 16);
        }
    }

    #[test]
    fn token_length() {
        for n in [0, 1, 128, 129] {
            let s = "x".repeat(n);
            for raw in [format!(r#"{{"k":"{s}"}}"#), format!(r#"{{"{s}":1}}"#)] {
                assert_eq!(decode(raw.as_bytes()).is_some(), (1..=128).contains(&n));
            }
        }
    }
}
