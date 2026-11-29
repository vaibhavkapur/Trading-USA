use crate::domain::*;
use std::collections::BTreeMap;

type Parsed<T> = Result<T, String>;
fn rows(source: &str) -> impl Iterator<Item = (usize, Vec<&str>)> {
    source.lines().enumerate().filter_map(|(n, line)| {
        let fields: Vec<_> = line.split('#').next()?.split_whitespace().collect();
        (!fields.is_empty()).then_some((n + 1, fields))
    })
}
fn number(s: &str, min: i64, max: i64) -> Parsed<i64> {
    s.parse::<i64>()
        .ok()
        .filter(|v| (min..=max).contains(v))
        .ok_or_else(|| format!("expected integer in {min}..={max}, got {s:?}"))
}
fn id(s: &str) -> Parsed<String> {
    if !s.is_empty()
        && s.len() <= 40
        && s.bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
    {
        Ok(s.into())
    } else {
        Err(format!("invalid identifier {s:?}"))
    }
}
fn header<'a>(rows: &mut impl Iterator<Item = (usize, Vec<&'a str>)>, kind: &str) -> Parsed<()> {
    match rows.next() {
        Some((_, f)) if f == [kind, "1"] => Ok(()),
        _ => Err(format!("expected {kind} 1 header")),
    }
}
pub fn config(source: &str) -> Parsed<Config> {
    let mut lines = rows(source);
    header(&mut lines, "SOR_CONFIG")?;
    let mut controls = None;
    let mut venues = BTreeMap::new();
    for (n, fields) in lines {
        let parse = || -> Parsed<()> {
            match fields.as_slice() {
                ["controls", age, timeout] if controls.is_none() => {
                    controls = Some((number(age, 0, 60000)?, number(timeout, 1, 60000)?));
                }
                ["venue", name, fee, travel, cancel, clip, protected] => {
                    let policy = VenuePolicy {
                        fee: number(fee, -10000, 10000)?,
                        travel: number(travel, 1, 60000)?,
                        cancel: number(cancel, 1, 60000)?,
                        clip: number(clip, 1, 1_000_000_000)?,
                        protected: number(protected, 0, 1)? == 1,
                    };
                    if venues.insert(id(name)?, policy).is_some() {
                        return Err(format!("duplicate venue {name}"));
                    }
                }
                _ => return Err("unexpected config record".into()),
            }
            Ok(())
        };
        let mut parse = parse;
        parse().map_err(|e| format!("line {n}: {e}"))?;
    }
    let (max_age, timeout) = controls.ok_or("missing controls")?;
    if venues.is_empty() {
        return Err("missing venue policies".into());
    }
    Ok(Config {
        max_age,
        timeout,
        venues,
    })
}

pub fn scenario(source: &str, config: &Config) -> Parsed<Scenario> {
    let mut lines = rows(source);
    header(&mut lines, "SOR_SCENARIO")?;
    let (n, meta) = lines.next().ok_or("missing metadata")?;
    let ["meta", name, seed, epoch, "synthetic"] = meta.as_slice() else {
        return Err(format!("line {n}: expected synthetic scenario metadata"));
    };
    let name = id(name)?;
    let seed = number(seed, 0, u32::MAX as i64)? as u32;
    let epoch = number(epoch, 0, 253402300799999)?;
    let (n, order) = lines.next().ok_or("missing parent")?;
    let ["parent", symbol, side, qty, limit, deadline] = order.as_slice() else {
        return Err(format!("line {n}: expected parent order"));
    };
    let parent = ParentOrder {
        symbol: id(symbol)?,
        side: match *side {
            "buy" => Side::Buy,
            "sell" => Side::Sell,
            _ => return Err(format!("line {n}: invalid side")),
        },
        quantity: number(qty, 1, 1_000_000_000)?,
        limit: number(limit, 1, 1_000_000_000)?,
        deadline: number(deadline, 1, 60000)?,
    };
    let mut events = Vec::new();
    let mut previous = 0;
    for (n, fields) in lines {
        let parse = || -> Parsed<MarketEvent> {
            let [kind, time, name, rest @ ..] = fields.as_slice() else {
                return Err("short market record".into());
            };
            let at = number(time, previous, 180000)?;
            if !config.venues.contains_key(*name) {
                return Err(format!("unknown venue {name}"));
            }
            let update = match (*kind, rest) {
                ("quote", [bid, bs, ask, az]) => {
                    let bid = number(bid, 1, 1_000_000_000)?;
                    Update::Quote(VenueQuote {
                        at,
                        bid,
                        bid_size: number(bs, 0, 1_000_000_000)?,
                        ask: number(ask, bid, 1_000_000_000)?,
                        ask_size: number(az, 0, 1_000_000_000)?,
                    })
                }
                ("status", ["up"]) => Update::Online(true),
                ("status", ["down"]) => Update::Online(false),
                _ => return Err("unexpected market record".into()),
            };
            Ok(MarketEvent {
                at,
                venue: name.to_string(),
                update,
            })
        };
        let event = parse().map_err(|e| format!("line {n}: {e}"))?;
        previous = event.at;
        events.push(event);
    }
    Ok(Scenario {
        name,
        seed,
        epoch,
        parent,
        events,
    })
}
