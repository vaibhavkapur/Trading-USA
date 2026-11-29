"""Simulated FIFO attribution and causal, same-session midpoint markouts."""

from bisect import bisect_right
from collections import Counter, deque
from dataclasses import dataclass
from decimal import Decimal as D
from decimal import localcontext
from typing import Optional


@dataclass(frozen=True)
class Fill:
    ts_ms: int
    order_id: int
    side: str
    price_ticks: int
    lots: int
    cancel_pending: bool


@dataclass
class PnLAttribution:
    realized: D = D(0)
    cash: D = D(0)
    fees: D = D(0)
    position: int = 0

    def __post_init__(self):
        self.entries = deque()

    def post(self, fill, unit, fee_bps):
        signed = fill.lots if fill.side == "B" else -fill.lots
        self.position += signed
        self.cash -= signed * fill.price_ticks * unit
        fee = abs(signed) * fill.price_ticks * unit * fee_bps / 10000
        self.fees += fee
        while signed and self.entries and (self.entries[0][0] > 0) != (signed > 0):
            size, entry = self.entries.popleft()
            closed = min(abs(size), abs(signed)) * (1 if size > 0 else -1)
            self.realized += closed * (fill.price_ticks - entry) * unit
            signed += closed
            if size != closed:
                self.entries.appendleft((size - closed, entry))
        if signed:
            self.entries.append((signed, fill.price_ticks))
        return fee

    def mark(self, mid, unit):
        unrealized = sum((qty * (mid - price) * unit for qty, price in self.entries), D(0))
        net = self.realized + unrealized - self.fees
        if net != self.cash - self.fees + self.position * mid * unit:
            raise ValueError("ledger reconciliation failed")
        return unrealized, net


def money(value):
    return format(value.normalize(), "f")


def analyze(rows, session, cfg, end_ms):
    with localcontext() as ctx:
        ctx.prec = 128
        return _analyze(rows, session, cfg, end_ms)


def _analyze(rows, session, cfg, end_ms):
    tick, lot = session.instrument.tick, session.instrument.lot
    unit = tick * lot
    ledger = PnLAttribution()
    fills = []
    books = [[]]
    ends = []
    resets = Counter()
    peak = quotes = cancels = 0
    last_mid: Optional[D] = None
    last_book_ts = None
    for row in rows:
        if row["v"] != 1:
            raise ValueError("unsupported core event version")
        kind, ts = row["event"], row["ts_ms"]
        if kind == "reset":
            ends.append(ts)
            books.append([])
            resets[row["reason"]] += 1
        elif kind == "book":
            last_mid = D(row["bid_ticks"] + row["ask_ticks"]) / 2
            last_book_ts = ts
            books[-1].append((ts, last_mid))
        elif kind == "quote":
            quotes += 1
        elif kind == "cancel_requested":
            cancels += 1
        elif kind == "fill":
            fill = Fill(**{name: row[name] for name in Fill.__dataclass_fields__})
            fee = ledger.post(fill, unit, D(cfg["maker_fee_bps"]))
            if (
                ledger.position != row["position_lots"]
                or abs(ledger.position) > cfg["inventory_cap_lots"]
            ):
                raise ValueError("inventory reconciliation failed")
            peak = max(peak, abs(ledger.position))
            fills.append(dict(row, fee_usd=money(fee), segment=len(books) - 1))
    if last_mid is None:
        raise ValueError("no valid valuation mark")
    # Last known healthy book at or before the horizon, never a later observation.
    timestamps = [[t for t, _ in segment] for segment in books]
    marked = marked_lots = 0
    markout = D(0)
    for row in fills:
        s = row.pop("segment")
        target = row["ts_ms"] + cfg["markout_ms"]
        i = bisect_right(timestamps[s], target) - 1
        row["markout_usd"] = None
        if i < 0 or target > end_ms or (s < len(ends) and target >= ends[s]):
            continue
        ts, mid = books[s][i]
        if target - ts > cfg["stale_ms"]:
            continue
        signed = row["lots"] if row["side"] == "B" else -row["lots"]
        amount = signed * (mid - row["price_ticks"]) * unit
        row["markout_usd"] = money(amount)
        markout += amount
        marked += 1
        marked_lots += abs(signed)
    unrealized, net = ledger.mark(last_mid, unit)
    return dict(
        simulated=True,
        quotes=quotes,
        cancel_requests=cancels,
        fills=len(fills),
        fills_during_cancel=sum(r["cancel_pending"] for r in fills),
        peak_abs_lots=peak,
        final_lots=ledger.position,
        realized_gross_usd=money(ledger.realized),
        unrealized_usd=money(unrealized),
        fees_usd=money(ledger.fees),
        net_usd=money(net),
        cash_after_fees_usd=money(ledger.cash - ledger.fees),
        last_mid_usd=money(last_mid * tick),
        last_mark_ts_ms=last_book_ts,
        final_mark_fresh=bool(books[-1]) and end_ms - last_book_ts <= cfg["stale_ms"],
        markout_ms=cfg["markout_ms"],
        marked_fills=marked,
        marked_lots=marked_lots,
        markout_usd=money(markout) if marked else None,
        resets=dict(resets),
    ), fills
