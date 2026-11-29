// Every text value comes from a checked identifier, a strategy name, or a literal.
// This closed alphabet needs no JSON escape sequences.
pub(crate) trait Field {
    fn json(&self) -> String;
}
impl Field for str {
    fn json(&self) -> String {
        debug_assert!(
            self.bytes()
                .all(|b| b.is_ascii_alphanumeric() || b"_-:".contains(&b))
        );
        format!("\"{self}\"")
    }
}
impl Field for String {
    fn json(&self) -> String {
        self.as_str().json()
    }
}
macro_rules! integer { ($($t:ty),*) => { $(impl Field for $t { fn json(&self) -> String { self.to_string() } })* }; }
integer!(i64, u64, u32, i128, usize, bool);
impl<T: Field> Field for Option<T> {
    fn json(&self) -> String {
        self.as_ref().map_or_else(|| "null".into(), Field::json)
    }
}

macro_rules! emit {
    ($out:expr, $ts:expr, $event:expr $(, $key:literal => $value:expr)* $(,)?) => {{
        use $crate::report::Field as _;
        let mut line = format!("{{\"v\":1,\"utc_ms\":{},\"event\":{}", $ts, ($event).json());
        $(line.push_str(concat!(",\"", $key, "\":")); line.push_str(&($value).json());)*
        line.push_str("}\n");
        $out.write_all(line.as_bytes())
    }};
}
pub(crate) use emit;
