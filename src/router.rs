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

pub fn allocate(
    book: &Book,
    parent: &ParentOrder,
    strategy: &Strategy,
    available: Shares,
) -> Vec<RouteDecision> {
    let mut decisions = Vec::new();
    let mut candidates = Vec::new();
    for (name, venue) in book {
        let touch = venue.quote.map(|q| q.touch(parent.side));
        let skip = if matches!(strategy, Strategy::Single(target) if target != name) {
            Some("single_venue")
        } else if !venue.online {
            Some("venue_down")
        } else if venue.child.is_some() {
            Some("outstanding_child")
        } else {
            match touch {
                None => Some("no_quote"),
                Some((_, 0)) => Some("empty"),
                Some((price, _)) if !parent.side.within(price, parent.limit) => {
                    Some("parent_limit")
                }
                _ => None,
            }
        };
        if let Some(reason) = skip {
            decisions.push(RouteDecision {
                venue: name.clone(),
                quantity: 0,
                price: touch.map(|x| x.0),
                score: None,
                reason,
            });
        } else if let Some((price, size)) = touch {
            let score = parent.side.sign() * price
                + if *strategy == Strategy::Cost {
                    venue.policy.fee
                } else {
                    0
                };
            candidates.push((score, name, price, size.min(venue.policy.clip)));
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
