use crate::{domain::*, report::emit, router::*};
use std::{
    collections::BTreeMap,
    io::{self, Write},
};

#[derive(Debug)]
pub struct Fill {
    pub child: u64,
    pub quantity: Shares,
    pub price: Money,
    pub fee_per_share: Money,
}
#[derive(Debug, Default)]
pub struct RouteMetrics {
    pub filled: Shares,
    pub notional: i128,
    pub fees: i128,
    pub children: u64,
    pub arrival_mid_x2: Option<Money>,
}
impl RouteMetrics {
    pub fn cost_x2(&self, side: Side) -> Option<i128> {
        let mid = self.arrival_mid_x2?;
        Some(
            i128::from(side.sign())
                * (2 * self.notional - i128::from(mid) * i128::from(self.filled))
                + 2 * self.fees,
        )
    }
    fn record(&mut self, f: &Fill) {
        self.filled += f.quantity;
        self.notional += i128::from(f.price) * i128::from(f.quantity);
        self.fees += i128::from(f.fee_per_share) * i128::from(f.quantity);
    }
}

#[derive(PartialOrd, Ord, PartialEq, Eq)]
enum Event {
    // Declaration order is the priority at a shared timestamp.
    Market(usize),
    CancelAck(u64, String),
    Arrival(u64, String),
    Timeout(u64, String),
    Deadline,
    Wake,
}
struct Replay<'a, W> {
    cfg: &'a Config,
    tape: &'a Scenario,
    strategy: &'a Strategy,
    out: W,
    queue: BTreeMap<Millis, Vec<Event>>,
    venues: Book,
    metrics: RouteMetrics,
}
impl<W: Write> Replay<'_, W> {
    fn schedule(&mut self, at: Millis, event: Event) {
        self.queue.entry(at).or_default().push(event);
    }
    fn reserved(&self) -> Shares {
        self.venues
            .values()
            .filter_map(|v| v.child.as_ref())
            .map(|c| c.quantity)
            .sum()
    }
    fn midpoint_x2(&self) -> Option<Money> {
        let quotes = self
            .venues
            .values()
            .filter(|v| v.online)
            .filter_map(|v| v.quote);
        let bid = quotes
            .clone()
            .filter(|q| q.bid_size > 0)
            .map(|q| q.bid)
            .max()?;
        let ask = quotes.filter(|q| q.ask_size > 0).map(|q| q.ask).min()?;
        (bid <= ask).then_some(bid + ask)
    }
    fn route(&mut self, now: Millis) -> io::Result<()> {
        let parent = &self.tape.parent;
        let free = parent.quantity - self.metrics.filled - self.reserved();
        if free == 0 {
            return Ok(());
        }
        let ts = self.tape.epoch + now;
        for d in allocate(
            &self.venues,
            parent,
            self.strategy,
            free,
            now,
            self.cfg.max_age,
        ) {
            emit!(self.out, ts, "decision", "venue" => d.venue, "reason" => d.reason, "score" => d.score,
                "touch" => d.price, "quantity" => d.quantity)?;
            if d.quantity == 0 {
                continue;
            }
            let venue = self.venues.get_mut(&d.venue).unwrap();
            self.metrics.children += 1;
            let id = self.metrics.children;
            let limit = d.price.expect("allocation has an executable price");
            venue.child = Some(ChildOrder {
                id,
                quantity: d.quantity,
                limit,
                cancel_pending: false,
            });
            let travel = venue.policy.travel;
            emit!(self.out, ts, "submit", "venue" => d.venue, "child" => id, "quantity" => d.quantity, "limit" => limit)?;
            self.schedule(now + travel, Event::Arrival(id, d.venue.clone()));
            self.schedule(now + self.cfg.timeout, Event::Timeout(id, d.venue));
        }
        Ok(())
    }
    fn active(&self, name: &str, id: u64) -> bool {
        self.venues[name].child.as_ref().is_some_and(|c| c.id == id)
    }
    fn cancel(&mut self, now: Millis, name: &str, id: u64, reason: &str) -> io::Result<()> {
        let venue = self.venues.get_mut(name).unwrap();
        let Some(child) = venue.child.as_mut() else {
            return Ok(());
        };
        if child.id != id || child.cancel_pending {
            return Ok(());
        }
        child.cancel_pending = true;
        let delay = venue.policy.cancel;
        emit!(self.out, self.tape.epoch + now, "cancel_request", "child" => id, "venue" => name, "reason" => reason)?;
        self.schedule(now + delay, Event::CancelAck(id, name.into()));
        Ok(())
    }
    fn arrive(&mut self, now: Millis, name: &str) -> io::Result<()> {
        let side = self.tape.parent.side;
        let guard = QuoteGuard::new(&self.venues, side, now, self.cfg.max_age);
        let venue = self.venues.get_mut(name).unwrap();
        let child = venue.child.take().unwrap();
        let ts = self.tape.epoch + now;
        let price = match guard.execution_price(venue, child.limit) {
            Ok(price) => price,
            Err(reason) => {
                return emit!(self.out, ts, "reject", "venue" => name, "child" => child.id,
                "quantity" => child.quantity, "reason" => reason);
            }
        };
        let fill = Fill {
            child: child.id,
            quantity: venue.quote.as_mut().unwrap().take(side, child.quantity),
            price,
            fee_per_share: venue.policy.fee,
        };
        self.metrics.record(&fill);
        emit!(self.out, ts, "fill", "venue" => name, "child" => fill.child, "quantity" => fill.quantity,
            "price" => fill.price, "fee_per_share" => fill.fee_per_share, "cancel_pending" => child.cancel_pending)?;
        if fill.quantity < child.quantity {
            emit!(self.out, ts, "ioc_cancel", "venue" => name, "child" => child.id, "quantity" => child.quantity - fill.quantity)?;
        }
        Ok(())
    }
    fn event(&mut self, now: Millis, event: Event) -> io::Result<()> {
        let ts = self.tape.epoch + now;
        match event {
            Event::Market(i) => {
                let e = &self.tape.events[i];
                let v = self.venues.get_mut(&e.venue).unwrap();
                match e.update {
                    Update::Quote(q) => {
                        v.quote = v.online.then_some(q);
                        emit!(self.out, ts, "quote", "venue" => e.venue, "bid" => q.bid, "bid_size" => q.bid_size,
                            "ask" => q.ask, "ask_size" => q.ask_size, "applied" => v.online)?;
                        self.schedule(now + self.cfg.max_age + 1, Event::Wake);
                    }
                    Update::Online(up) => {
                        if v.online != up {
                            v.quote = None;
                        }
                        v.online = up;
                        emit!(self.out, ts, "status", "venue" => e.venue, "online" => up)?;
                    }
                }
            }
            Event::CancelAck(id, name) if self.active(&name, id) => {
                let c = self.venues.get_mut(&name).unwrap().child.take().unwrap();
                emit!(self.out, ts, "cancel_ack", "child" => id, "venue" => name, "quantity" => c.quantity)?;
            }
            Event::Arrival(id, name) if self.active(&name, id) => self.arrive(now, &name)?,
            Event::Timeout(id, name) => self.cancel(now, &name, id, "timeout")?,
            Event::Deadline => {
                let ids: Vec<_> = self
                    .venues
                    .iter()
                    .filter_map(|(n, v)| Some((n.clone(), v.child.as_ref()?.id)))
                    .collect();
                for (name, id) in ids {
                    self.cancel(now, &name, id, "deadline")?;
                }
            }
            _ => {}
        }
        Ok(())
    }
    fn play(mut self) -> io::Result<RouteMetrics> {
        let parent = &self.tape.parent;
        let strategy = match self.strategy {
            Strategy::Price => "price".into(),
            Strategy::Cost => "cost".into(),
            Strategy::Single(v) => format!("single:{v}"),
        };
        emit!(self.out, self.tape.epoch, "start", "scenario" => self.tape.name, "seed" => self.tape.seed, "strategy" => strategy,
            "source" => "synthetic", "symbol" => parent.symbol, "side" => if parent.side == Side::Buy {"buy"} else {"sell"},
            "quantity" => parent.quantity, "limit" => parent.limit, "deadline_ms" => parent.deadline,
            "timeout_ms" => self.cfg.timeout, "max_age_ms" => self.cfg.max_age)?;
        for (name, v) in &self.venues {
            emit!(self.out, self.tape.epoch, "venue_policy", "venue" => name, "fee_per_share" => v.policy.fee,
                "travel_ms" => v.policy.travel, "cancel_ms" => v.policy.cancel, "clip" => v.policy.clip, "protected" => v.policy.protected)?;
        }
        self.schedule(0, Event::Wake);
        self.schedule(parent.deadline, Event::Deadline);
        for (i, e) in self.tape.events.iter().enumerate() {
            self.schedule(e.at, Event::Market(i));
        }
        while let Some((now, mut batch)) = self.queue.pop_first() {
            batch.sort_unstable();
            for event in batch {
                self.event(now, event)?;
            }
            if now == 0 {
                self.metrics.arrival_mid_x2 = self.midpoint_x2();
            }
            if now < parent.deadline {
                self.route(now)?;
            }
            let filled = self.metrics.filled;
            let reserved = self.reserved();
            let free = parent.quantity - filled - reserved;
            assert!(free >= 0, "parent reservations exceeded remaining shares");
            emit!(self.out, self.tape.epoch + now, "balance", "filled" => filled, "reserved" => reserved, "free" => free)?;
            if filled == parent.quantity || (now >= parent.deadline && reserved == 0) {
                emit!(self.out, self.tape.epoch + now, "metrics", "requested" => parent.quantity, "filled" => filled,
                    "fill_rate_ppm" => filled * 1_000_000 / parent.quantity, "unfilled" => parent.quantity - filled, "reserved" => reserved, "children" => self.metrics.children,
                    "notional" => self.metrics.notional, "fees" => self.metrics.fees, "arrival_mid_x2" => self.metrics.arrival_mid_x2,
                    "effective_cost_x2" => self.metrics.cost_x2(parent.side))?;
                break;
            }
        }
        Ok(self.metrics)
    }
}
pub fn run(
    cfg: &Config,
    tape: &Scenario,
    strategy: &Strategy,
    out: impl Write,
) -> io::Result<RouteMetrics> {
    Replay {
        cfg,
        tape,
        strategy,
        out,
        queue: BTreeMap::new(),
        venues: book(cfg),
        metrics: RouteMetrics::default(),
    }
    .play()
}
