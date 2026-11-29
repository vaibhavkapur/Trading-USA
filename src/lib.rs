use std::collections::BTreeMap;

pub type Depth = BTreeMap<i64, i64>;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Side {
    Bid,
    Ask,
}
impl Side {
    pub fn code(self) -> &'static str {
        match self {
            Self::Bid => "B",
            Self::Ask => "A",
        }
    }
    pub fn sign(self) -> i64 {
        match self {
            Self::Bid => 1,
            Self::Ask => -1,
        }
    }
}
#[derive(Clone, Copy)]
pub enum Policy {
    Fixed,
    Skew,
}
#[derive(Clone, Copy)]
pub struct Config {
    pub policy: Policy,
    pub optimistic: bool,
    pub half_spread: i64,
    pub skew: i64,
    pub order_lots: i64,
    pub cap: i64,
    pub cancel_ms: i64,
}

#[derive(Clone, Copy, Default)]
pub struct Inventory(pub i64);

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct QuoteIntent {
    pub price: i64,
    pub lots: i64,
}

pub struct Book {
    pub bids: Depth,
    pub asks: Depth,
    pub bid: i64,
    pub ask: i64,
}

impl Book {
    pub fn new(bids: Depth, asks: Depth) -> Result<Self, String> {
        let bid = *bids.keys().next_back().ok_or("empty bids")?;
        let ask = *asks.keys().next().ok_or("empty asks")?;
        if bid >= ask {
            return Err("crossed book".into());
        }
        Ok(Self {
            bids,
            asks,
            bid,
            ask,
        })
    }
    pub fn intent(&self, cfg: &Config, inventory: Inventory, side: Side) -> Option<QuoteIntent> {
        let lots = cfg.order_lots.min(cfg.cap - side.sign() * inventory.0);
        let shift = match cfg.policy {
            Policy::Fixed => 0,
            Policy::Skew => {
                (i128::from(inventory.0) * i128::from(cfg.skew) / i128::from(cfg.cap)) as i64
            }
        };
        let twice_mid = self.bid + self.ask;
        let price = match side {
            Side::Bid => (twice_mid / 2 - cfg.half_spread - shift).min(self.ask - 1),
            Side::Ask => ((twice_mid + 1) / 2 + cfg.half_spread - shift).max(self.bid + 1),
        };
        (price > 0 && lots > 0).then_some(QuoteIntent { price, lots })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn quotes_are_passive_and_reserve_capacity() {
        for policy in [Policy::Fixed, Policy::Skew] {
            let cfg = Config {
                policy,
                optimistic: false,
                half_spread: 2,
                skew: 20,
                order_lots: 4,
                cap: 9,
                cancel_ms: 40,
            };
            for spread in 1..16 {
                let book =
                    Book::new(Depth::from([(100, 1)]), Depth::from([(100 + spread, 1)])).unwrap();
                for pos in -9..=9 {
                    let bid = book.intent(&cfg, Inventory(pos), Side::Bid);
                    let ask = book.intent(&cfg, Inventory(pos), Side::Ask);
                    if let Some(b) = bid {
                        assert!(b.price < book.ask && pos + b.lots <= 9);
                    }
                    if let Some(a) = ask {
                        assert!(a.price > book.bid && pos - a.lots >= -9);
                    }
                    if let (Some(b), Some(a)) = (bid, ask) {
                        assert!(b.price < a.price);
                    }
                    assert_eq!(bid.is_none(), pos == 9);
                    assert_eq!(ask.is_none(), pos == -9);
                }
            }
        }
    }

    #[test]
    fn half_tick_rounds_outward() {
        let b = Book::new(Depth::from([(100, 2)]), Depth::from([(103, 1)])).unwrap();
        let c = Config {
            policy: Policy::Fixed,
            optimistic: false,
            half_spread: 1,
            skew: 0,
            order_lots: 2,
            cap: 3,
            cancel_ms: 0,
        };
        assert_eq!(b.intent(&c, Inventory(0), Side::Bid).unwrap().price, 100);
        assert_eq!(b.intent(&c, Inventory(0), Side::Ask).unwrap().price, 103);
    }
}
pub mod engine;
