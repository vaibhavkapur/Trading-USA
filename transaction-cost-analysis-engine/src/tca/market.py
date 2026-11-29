from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from operator import attrgetter

from .domain import Quote, Trade


class QualityFlag(StrEnum):
    UNMATCHED = "unmatched_instrument"
    MISSING = "missing_quote"
    STALE = "stale_quote"
    NO_TRADES = "no_window_trades"
    NO_FUTURE = "no_post_fill_quote"


@dataclass(frozen=True)
class MarketBenchmark:
    value: Decimal | None
    observed_at: datetime | None = None
    flag: QualityFlag | None = None


class Market:
    def __init__(self, quotes: list[Quote], trades: list[Trade], max_age_seconds: int):
        self.max_age = timedelta(seconds=max_age_seconds)
        self.quotes = defaultdict(list)
        self.trades = defaultdict(list)
        for q in sorted(quotes, key=attrgetter("ts")):
            self.quotes[q.symbol].append(q)
        for t in sorted(trades, key=attrgetter("ts")):
            self.trades[t.symbol].append(t)
        self.symbols = self.quotes.keys() | self.trades.keys()

    def midpoint(self, symbol: str, target: datetime) -> MarketBenchmark:
        rows = self.quotes.get(symbol, [])
        end = bisect_right(rows, target, key=attrgetter("ts"))
        if end == 0:
            flag = QualityFlag.MISSING if symbol in self.symbols else QualityFlag.UNMATCHED
            return MarketBenchmark(None, flag=flag)
        q = rows[end - 1]
        if target - q.ts > self.max_age:
            return MarketBenchmark(None, q.ts, QualityFlag.STALE)
        return MarketBenchmark((q.bid + q.ask) / 2, q.ts)

    def window_vwap(self, symbol: str, start: datetime, end: datetime) -> MarketBenchmark:
        rows = self.trades.get(symbol, [])
        first = bisect_left(rows, start, key=attrgetter("ts"))
        last = bisect_right(rows, end, key=attrgetter("ts"))
        window = rows[first:last]
        if not window:
            return MarketBenchmark(None, flag=QualityFlag.NO_TRADES)
        volume = sum(t.quantity for t in window)
        return MarketBenchmark(sum(t.price * t.quantity for t in window) / volume, window[-1].ts)
