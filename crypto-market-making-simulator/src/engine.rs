use super::{Book, Config, Inventory, Side};
use std::io::{self, Write};

#[derive(Debug)]
pub struct QueueEstimate(pub i64);
#[derive(Debug)]
pub struct SimOrder {
    pub id: u64,
    pub side: Side,
    pub price: i64,
    pub remaining: i64,
    pub ahead: QueueEstimate,
    entered_at: i64,
    cancel_at: Option<i64>,
}

impl SimOrder {
    // A print consumes displayed priority first; a cancellation at the venue never improves it.
    fn consume(&mut self, price: i64, lots: i64) -> i64 {
        if (price - self.price) * self.side.sign() > 0 {
            return 0;
        }
        let ahead_traded = self.ahead.0.min(lots);
        self.ahead.0 -= ahead_traded;
        let filled = self.remaining.min(lots - ahead_traded);
        self.remaining -= filled;
        filled
    }

    fn log(
        &self,
        out: &mut impl Write,
        ts: i64,
        kind: &str,
        lots: i64,
        position: i64,
    ) -> io::Result<()> {
        writeln!(
            out,
            r#"{{"v":1,"ts_ms":{ts},"event":"{kind}","order_id":{},"side":"{}","price_ticks":{},"lots":{lots},"ahead_lots":{},"position_lots":{position},"cancel_pending":{}}}"#,
            self.id,
            self.side.code(),
            self.price,
            self.ahead.0,
            self.cancel_at.is_some()
        )
    }
}

pub struct Engine<W: Write> {
    cfg: Config,
    out: W,
    orders: [Option<SimOrder>; 2],
    next_id: u64,
    position: Inventory,
}

impl<W: Write> Engine<W> {
    pub fn new(cfg: Config, out: W) -> Self {
        Self {
            cfg,
            out,
            orders: [None, None],
            next_id: 1,
            position: Inventory(0),
        }
    }
    pub fn expire(&mut self, ts: i64) -> io::Result<()> {
        // Caller advances the clock in order; several requests may expire between market events.
        let mut due: Vec<_> = self
            .orders
            .iter()
            .enumerate()
            .filter_map(|(i, o)| o.as_ref()?.cancel_at.filter(|t| *t <= ts).map(|t| (t, i)))
            .collect();
        due.sort_unstable();
        for (time, i) in due {
            let o = self.orders[i].take().unwrap();
            o.log(
                &mut self.out,
                time,
                "cancelled",
                o.remaining,
                self.position.0,
            )?;
        }
        Ok(())
    }
    pub fn reset(&mut self, ts: i64, reason: &str) -> io::Result<()> {
        self.orders = [None, None];
        writeln!(
            self.out,
            r#"{{"v":1,"ts_ms":{ts},"event":"reset","reason":"{reason}"}}"#
        )
    }
    pub fn book(&mut self, ts: i64, book: Book) -> io::Result<()> {
        writeln!(
            self.out,
            r#"{{"v":1,"ts_ms":{ts},"event":"book","bid_ticks":{},"ask_ticks":{}}}"#,
            book.bid, book.ask
        )?;
        let sides = [Side::Bid, Side::Ask];
        let intents = sides.map(|s| book.intent(&self.cfg, self.position, s));
        for (slot, intent) in self.orders.iter_mut().zip(intents) {
            if let Some(order) = slot {
                // Preserve queue priority for partially filled orders with sufficient capacity.
                let keep =
                    intent.is_some_and(|q| q.price == order.price && q.lots >= order.remaining);
                if !keep && order.cancel_at.is_none() {
                    order.cancel_at = Some(ts + self.cfg.cancel_ms);
                    order.log(
                        &mut self.out,
                        ts,
                        "cancel_requested",
                        order.remaining,
                        self.position.0,
                    )?;
                }
            }
        }
        self.expire(ts)?;
        for (i, intent) in intents.into_iter().enumerate() {
            let Some(intent) = intent else { continue };
            if self.orders[i].is_some() {
                continue;
            }
            let side = sides[i];
            if self.orders[1 - i]
                .as_ref()
                .is_some_and(|o| (intent.price - o.price) * side.sign() >= 0)
            {
                continue;
            }
            let levels = match side {
                Side::Bid => &book.bids,
                Side::Ask => &book.asks,
            };
            // A resting order outside displayed depth has unknown queue priority.
            // Suppress it unless it improves on a visible price on its side.
            let visible = match side {
                Side::Bid => intent.price >= *levels.keys().next().unwrap(),
                Side::Ask => intent.price <= *levels.keys().next_back().unwrap(),
            };
            if !visible {
                continue;
            }
            let ahead = if self.cfg.optimistic {
                0
            } else {
                *levels.get(&intent.price).unwrap_or(&0)
            };
            let order = SimOrder {
                id: self.next_id,
                price: intent.price,
                side,
                remaining: intent.lots,
                ahead: QueueEstimate(ahead),
                entered_at: ts,
                cancel_at: None,
            };
            self.next_id += 1;
            order.log(&mut self.out, ts, "quote", order.remaining, self.position.0)?;
            self.orders[i] = Some(order);
        }
        Ok(())
    }
    pub fn trade(
        &mut self,
        ts: i64,
        executed_at: i64,
        side: Side,
        price: i64,
        lots: i64,
    ) -> io::Result<()> {
        let slot = &mut self.orders[usize::from(side == Side::Ask)];
        if let Some(order) = slot {
            if executed_at < order.entered_at {
                return Ok(());
            }
            let before = order.ahead.0;
            let filled = order.consume(price, lots);
            if filled > 0 {
                self.position.0 += filled * side.sign();
                order.log(&mut self.out, ts, "fill", filled, self.position.0)?;
            } else if before != order.ahead.0 {
                order.log(
                    &mut self.out,
                    ts,
                    "queue",
                    before - order.ahead.0,
                    self.position.0,
                )?;
            }
            if order.remaining == 0 {
                *slot = None
            }
        }
        Ok(())
    }

    pub fn finish(mut self) -> io::Result<()> {
        self.out.flush()
    }
}
