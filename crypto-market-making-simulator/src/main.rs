use mm_replay::{engine::Engine, Book, Config, Depth, Policy, Side};
use std::io::{self, BufRead, BufWriter};

fn number(s: &str, min: i64, max: i64) -> Result<i64, String> {
    s.parse::<i64>()
        .ok()
        .filter(|n| (min..=max).contains(n))
        .ok_or_else(|| format!("invalid integer {s}"))
}
const MAX: i64 = 1_000_000_000_000_000;
fn depth(s: &str) -> Result<Depth, String> {
    let mut levels = Depth::new();
    for pair in s.split(',') {
        let (price, size) = pair.split_once(':').ok_or("expected price:quantity")?;
        if levels
            .insert(number(price, 1, MAX)?, number(size, 1, MAX)?)
            .is_some()
        {
            return Err("duplicate price".into());
        }
    }
    Ok(levels)
}
fn run() -> Result<(), String> {
    let mut lines = io::stdin().lock().lines();
    let header = lines
        .next()
        .ok_or("missing v1 config")?
        .map_err(|e| e.to_string())?;
    let fields: Vec<_> = header.split_whitespace().collect();
    let ["v1", policy, queue, half, skew, size, cap, delay] = fields[..] else {
        return Err("invalid v1 config".into());
    };
    let cfg = Config {
        policy: match policy {
            "fixed" => Policy::Fixed,
            "skew" => Policy::Skew,
            _ => return Err("unknown policy".into()),
        },
        optimistic: match queue {
            "optimistic" => true,
            "conservative" => false,
            _ => return Err("unknown queue".into()),
        },
        half_spread: number(half, 1, MAX)?,
        skew: number(skew, 0, MAX)?,
        order_lots: number(size, 1, MAX)?,
        cap: number(cap, 1, MAX)?,
        cancel_ms: number(delay, 0, 86_400_000)?,
    };
    let mut engine = Engine::new(cfg, BufWriter::new(io::stdout().lock()));
    let mut previous = 0;
    for (i, line) in lines.enumerate() {
        let line = line.map_err(|e| e.to_string())?;
        let fields: Vec<_> = line.split_whitespace().collect();
        let (time, event) = fields.split_first().ok_or("empty event")?;
        let ts = number(time, previous, i64::MAX - 86_400_000)?;
        engine.expire(ts).map_err(|e| e.to_string())?;
        match *event {
            ["book", b, a] => engine.book(ts, Book::new(depth(b)?, depth(a)?)?),
            ["trade", s, p, q, ref time @ ..] if time.len() <= 1 => engine.trade(
                ts,
                match time.first() {
                    Some(t) => number(t, 0, i64::MAX)?,
                    None => ts,
                },
                match s {
                    "B" => Side::Bid,
                    "A" => Side::Ask,
                    _ => return Err("invalid maker side".into()),
                },
                number(p, 1, MAX)?,
                number(q, 1, MAX)?,
            ),
            ["reset", r] if r.bytes().all(|c| c.is_ascii_lowercase() || c == b'_') => {
                engine.reset(ts, r)
            }
            ["clock"] => Ok(()),
            _ => return Err(format!("invalid event at line {}", i + 2)),
        }
        .map_err(|e| e.to_string())?;
        previous = ts;
    }
    engine.finish().map_err(|e| e.to_string())
}
fn main() {
    if let Err(e) = run() {
        eprintln!("replay input error: {e}");
        std::process::exit(1)
    }
}
