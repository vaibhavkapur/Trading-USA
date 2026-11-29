use std::collections::BTreeMap;

// Prices and per-share fees are in ten-thousandths of one USD.
pub type Money = i64;
pub type Shares = i64;
pub type Millis = i64;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Side {
    Buy,
    Sell,
}
impl Side {
    pub fn sign(self) -> i64 {
        if self == Self::Buy { 1 } else { -1 }
    }
    pub fn within(self, price: Money, limit: Money) -> bool {
        self.sign() * price <= self.sign() * limit
    }
}

#[derive(Debug)]
pub struct ParentOrder {
    pub symbol: String,
    pub side: Side,
    pub quantity: Shares,
    pub limit: Money,
    pub deadline: Millis,
}

#[derive(Clone, Debug)]
pub struct VenuePolicy {
    pub fee: Money,
    pub travel: Millis,
    pub cancel: Millis,
    pub clip: Shares,
    pub protected: bool,
}

#[derive(Clone, Copy, Debug)]
pub struct VenueQuote {
    pub at: Millis,
    pub bid: Money,
    pub bid_size: Shares,
    pub ask: Money,
    pub ask_size: Shares,
}
impl VenueQuote {
    pub fn touch(self, side: Side) -> (Money, Shares) {
        match side {
            Side::Buy => (self.ask, self.ask_size),
            Side::Sell => (self.bid, self.bid_size),
        }
    }
    pub fn take(&mut self, side: Side, requested: Shares) -> Shares {
        let size = match side {
            Side::Buy => &mut self.ask_size,
            Side::Sell => &mut self.bid_size,
        };
        let executed = requested.min(*size);
        *size -= executed;
        executed
    }
}

#[derive(Clone, Debug)]
pub enum Update {
    Quote(VenueQuote),
    Online(bool),
}
#[derive(Debug)]
pub struct MarketEvent {
    pub at: Millis,
    pub venue: String,
    pub update: Update,
}
#[derive(Debug)]
pub struct Config {
    pub venues: BTreeMap<String, VenuePolicy>,
    pub max_age: Millis,
    pub timeout: Millis,
}
#[derive(Debug)]
pub struct Scenario {
    pub name: String,
    pub seed: u32,
    pub epoch: Millis,
    pub parent: ParentOrder,
    pub events: Vec<MarketEvent>,
}
