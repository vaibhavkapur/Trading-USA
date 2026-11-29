use crate::domain::*;
use std::collections::BTreeMap;

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Strategy {
    Price,
    Cost,
    Single(String),
}
impl Strategy {
    pub fn parse(name: &str, cfg: &Config) -> Result<Self, String> {
        match name {
            "price" => Ok(Self::Price),
            "cost" => Ok(Self::Cost),
            _ => name
                .strip_prefix("single:")
                .filter(|v| cfg.venues.contains_key(*v))
                .map(|v| Self::Single(v.into()))
                .ok_or_else(|| format!("unknown strategy or venue {name:?}")),
        }
    }
}

#[derive(Clone, Debug)]
pub struct ChildOrder {
    pub id: u64,
    pub quantity: Shares,
    pub limit: Money,
    pub cancel_pending: bool,
}
#[derive(Debug)]
pub struct Venue {
    pub policy: VenuePolicy,
    pub online: bool,
    pub quote: Option<VenueQuote>,
    pub child: Option<ChildOrder>,
}
pub type Book = BTreeMap<String, Venue>;
pub fn book(config: &Config) -> Book {
    config
        .venues
        .iter()
        .map(|(name, policy)| {
            (
                name.clone(),
                Venue {
                    policy: policy.clone(),
                    online: true,
                    quote: None,
                    child: None,
                },
            )
        })
        .collect()
}

#[derive(Debug)]
pub struct RouteDecision {
    pub venue: String,
    pub quantity: Shares,
    pub price: Option<Money>,
    pub score: Option<Money>,
    pub reason: &'static str,
}

pub struct QuoteGuard {
    side: Side,
    now: Millis,
    max_age: Millis,
    best_protected: Option<Money>,
}
impl QuoteGuard {
    pub fn new(book: &Book, side: Side, now: Millis, max_age: Millis) -> Self {
        let best_protected = book
            .values()
            .filter(|v| v.online && v.policy.protected)
            .filter_map(|v| v.quote)
            .filter(|q| now - q.at <= max_age)
            .map(|q| q.touch(side))
            .filter(|(_, size)| *size > 0)
            .map(|(price, _)| price)
            .min_by_key(|price| side.sign() * price);
        Self {
            side,
            now,
            max_age,
            best_protected,
        }
    }

    fn check(
        &self,
        v: &Venue,
        limit: Money,
        limit_reason: &'static str,
    ) -> Result<(Money, Shares), &'static str> {
        if !v.online {
            return Err("venue_down");
        }
        let quote = v.quote.ok_or("no_quote")?;
        if self.now - quote.at > self.max_age {
            return Err("stale_quote");
        }
        let (price, size) = quote.touch(self.side);
        if size == 0 {
            return Err("empty");
        }
        if !self.side.within(price, limit) {
            return Err(limit_reason);
        }
        if self
            .best_protected
            .is_some_and(|best| !self.side.within(price, best))
        {
            return Err("better_protected_quote");
        }
        Ok((price, size))
    }

    pub fn execution_price(&self, v: &Venue, limit: Money) -> Result<Money, &'static str> {
        self.check(v, limit, "child_limit").map(|(price, _)| price)
    }
}

pub fn allocate(
    book: &Book,
    parent: &ParentOrder,
    strategy: &Strategy,
    available: Shares,
    now: Millis,
    max_age: Millis,
) -> Vec<RouteDecision> {
    let guard = QuoteGuard::new(book, parent.side, now, max_age);
    let mut decisions = Vec::new();
    let mut candidates = Vec::new();
    for (name, venue) in book {
        let eligible = if matches!(strategy, Strategy::Single(target) if target != name) {
            Err("single_venue")
        } else if venue.child.is_some() {
            Err("outstanding_child")
        } else {
            guard.check(venue, parent.limit, "parent_limit")
        };
        match eligible {
            Err(reason) => decisions.push(RouteDecision {
                venue: name.clone(),
                quantity: 0,
                price: venue.quote.map(|q| q.touch(parent.side).0),
                score: None,
                reason,
            }),
            Ok((price, size)) => {
                let score = parent.side.sign() * price
                    + if *strategy == Strategy::Cost {
                        venue.policy.fee
                    } else {
                        0
                    };
                candidates.push((score, name, price, size.min(venue.policy.clip)));
            }
        }
    }
    candidates.sort_unstable();
    let mut left = available;
    for (score, name, price, capacity) in candidates {
        let quantity = left.min(capacity);
        left -= quantity;
        decisions.push(RouteDecision {
            venue: name.clone(),
            quantity,
            price: Some(price),
            score: Some(score),
            reason: if quantity == 0 {
                "fully_allocated"
            } else {
                "selected"
            },
        });
    }
    decisions
}
