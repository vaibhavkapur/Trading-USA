use crate::domain::*;
use std::collections::BTreeMap;

#[derive(Default)]
struct Interval {
    low: i128,
    high: i128,
}

fn freshness(as_of: u64, now: u64, max_age: u64, reasons: &mut Vec<Reason>) {
    match now.checked_sub(as_of) {
        None => reasons.push(Reason::FutureData),
        Some(age) if age > max_age => reasons.push(Reason::StaleData),
        _ => {}
    }
}

fn quote<'a>(
    ledger: &'a Ledger,
    symbol: &str,
    now: u64,
    reasons: &mut Vec<Reason>,
) -> Option<&'a Quote> {
    match ledger.snapshot.quotes.get(symbol) {
        Some(q) => {
            freshness(q.as_of_ms, now, ledger.policy.max_age_ms, reasons);
            Some(q)
        }
        None => {
            reasons.push(Reason::MissingQuote);
            None
        }
    }
}

fn projected(
    ledger: &Ledger,
    account: &AccountSnapshot,
    order: &OrderIntent,
    now: u64,
    reasons: &mut Vec<Reason>,
) -> Option<(i128, i128)> {
    let mut bands: BTreeMap<&str, Interval> = BTreeMap::new();
    for (symbol, quantity) in &account.positions {
        if *quantity == 0 {
            continue;
        }
        let q = quote(ledger, symbol, now, reasons)?;
        let marked = i128::from(*quantity) * i128::from(q.mark_cents.0);
        bands.insert(
            symbol,
            Interval {
                low: marked,
                high: marked,
            },
        );
    }
    let open = ledger
        .reservations
        .values()
        .filter(|r| r.order.account == order.account)
        .map(|r| (&r.order, r.remaining))
        .chain(std::iter::once((order, order.quantity)));
    for (intent, remaining) in open {
        let q = quote(ledger, &intent.symbol, now, reasons)?;
        let value = i128::from(remaining) * i128::from(q.mark_cents.max(intent.limit_cents).0);
        let band = bands.entry(&intent.symbol).or_default();
        match intent.side {
            Side::Buy => band.high = band.high.checked_add(value)?,
            Side::Sell => band.low = band.low.checked_sub(value)?,
        }
    }
    let (mut gross, mut low, mut high) = (0i128, 0i128, 0i128);
    for band in bands.values() {
        gross = gross.checked_add(band.low.checked_abs()?.max(band.high.checked_abs()?))?;
        low = low.checked_add(band.low)?;
        high = high.checked_add(band.high)?;
    }
    Some((gross, low.checked_abs()?.max(high.checked_abs()?)))
}

/// Evaluate under the same transaction that supplied the duplicate and rate facts.
pub(crate) fn evaluate(
    ledger: &Ledger,
    order: &OrderIntent,
    now: u64,
    duplicate: bool,
    prior_attempts: u64,
) -> RiskDecision {
    let p = &ledger.policy;
    let mut reasons = Vec::new();
    let valid = valid_id(&order.id)
        && valid_id(&order.account)
        && valid_symbol(&order.symbol)
        && order.quantity > 0
        && order.limit_cents.0 > 0;
    if !valid {
        reasons.push(Reason::InvalidOrder);
    }
    if ledger.inconsistent {
        reasons.push(Reason::StateInconsistent);
    }
    if now < ledger.last_ms {
        reasons.push(Reason::ClockRegression);
    }
    if duplicate {
        reasons.push(Reason::DuplicateOrder);
    }
    if ledger.switches.global {
        reasons.push(Reason::GlobalKill);
    }
    if ledger.switches.accounts.contains(&order.account) {
        reasons.push(Reason::AccountKill);
    }
    if p.restricted_symbols.contains(&order.symbol) {
        reasons.push(Reason::RestrictedSymbol);
    }
    if order.quantity > p.max_quantity {
        reasons.push(Reason::MaxQuantity);
    }
    if i128::from(order.quantity) * i128::from(order.limit_cents.0)
        > i128::from(p.max_order_cents.0)
    {
        reasons.push(Reason::MaxOrderNotional);
    }
    let mut projection = None;
    if let Some(account) = ledger.snapshot.accounts.get(&order.account) {
        freshness(account.as_of_ms, now, p.max_age_ms, &mut reasons);
        if prior_attempts >= u64::from(p.max_orders_in_window) {
            reasons.push(Reason::OrderRate);
        }
        if valid {
            if let Some(q) = quote(ledger, &order.symbol, now, &mut reasons) {
                let mark = i128::from(q.mark_cents.0);
                if (i128::from(order.limit_cents.0) - mark).abs() * 10000
                    > mark * i128::from(p.collar_bps)
                {
                    reasons.push(Reason::PriceCollar);
                }
            }
            projection = projected(ledger, account, order, now, &mut reasons);
            match projection {
                Some((gross, net)) => {
                    if gross > i128::from(p.max_gross_cents.0) {
                        reasons.push(Reason::GrossExposure);
                    }
                    if net > i128::from(p.max_net_cents.0) {
                        reasons.push(Reason::NetExposure);
                    }
                }
                None if !reasons.contains(&Reason::MissingQuote) => {
                    reasons.push(Reason::StateInconsistent)
                }
                _ => {}
            }
        }
    } else {
        reasons.push(Reason::UnknownAccount);
    }
    reasons.sort_unstable();
    reasons.dedup();
    RiskDecision {
        schema_version: 1,
        at_ms: now,
        policy_version: p.version,
        order_id: order.id.clone(),
        account: order.account.clone(),
        allowed: reasons.is_empty(),
        reason_codes: reasons,
        projected_gross_cents: projection.map(|x| x.0.to_string()),
        projected_abs_net_cents: projection.map(|x| x.1.to_string()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;
    fn input() -> (Ledger, OrderIntent) {
        let snapshot = serde_json::from_str(include_str!("../fixtures/snapshot.json")).unwrap();
        let policy = serde_json::from_str(include_str!("../config/policy.json")).unwrap();
        let order = OrderIntent {
            id: "ord".into(),
            account: "PAPER".into(),
            symbol: "ALFA".into(),
            side: Side::Buy,
            quantity: 8,
            limit_cents: Cents(10000),
        };
        (
            Ledger {
                snapshot,
                policy,
                reservations: BTreeMap::new(),
                switches: Default::default(),
                inconsistent: false,
                last_ms: 0,
            },
            order,
        )
    }
    const T: u64 = 1764599400000;
    proptest! {
        #[test]
        fn flat_account_matches_independent_limits(qty in 0..25u32, price in 9850..10151i64, sell in any::<bool>()) {
            let (l, mut o)=input();
            o.quantity=qty; o.limit_cents=Cents(price);
            if sell {o.side=Side::Sell;}
            let expected = qty>0 && qty<=10 && (9900..=10100).contains(&price)
                && i64::from(qty)*price<=100000 && i64::from(qty)*price.max(10000)<=80000;
            prop_assert_eq!(evaluate(&l,&o,T,false,0).allowed,expected);
        }
    }
    #[test]
    fn freshness_and_rate_edges_are_inclusive() {
        let (l, o) = input();
        assert!(evaluate(&l, &o, T + 5000, false, 15).allowed);
        assert_eq!(
            evaluate(&l, &o, T + 5001, false, 16).reason_codes,
            vec![Reason::StaleData, Reason::OrderRate]
        );
        assert_eq!(
            evaluate(&l, &o, T - 1, false, 0).reason_codes,
            vec![Reason::FutureData]
        );
    }
}

/// Pure decision for a host that serializes snapshot reads and reservation writes together.
pub fn snapshot_decision(
    ledger: &Ledger,
    order: &OrderIntent,
    now: u64,
    attempts: u64,
) -> Result<RiskDecision, &'static str> {
    if !ledger.policy.valid() || !ledger.snapshot.valid() {
        return Err("invalid policy or snapshot");
    }
    Ok(evaluate(ledger, order, now, false, attempts))
}
