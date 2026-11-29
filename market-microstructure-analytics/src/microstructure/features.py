"""Causal event-time replay. Outcomes are computed in a separate pass."""

import math
from collections import defaultdict, deque
from dataclasses import dataclass

from .book import VenueBook, View, composite
from .domain import MS, USD, DatasetManifest, MarketEvent, Settings, Trade


@dataclass(frozen=True, slots=True)
class WindowFeatures:
    session: str
    instrument: str
    scope: str
    venue: str
    sequence: int
    ts_event: int
    kind: str
    status: str
    epoch: int
    expires_ns: int
    spread_usd: float | None
    depth_shares: int | None
    imbalance: float | None
    mid_usd: float | None
    microprice_usd: float | None
    price_usd: float | None
    side: int | None
    sign_source: str | None
    signed_volume_shares: int
    unknown_volume_shares: int
    realized_volatility: float | None


@dataclass(frozen=True)
class QualityIssue:
    session: str
    instrument: str
    scope: str
    ts_event: int
    sequence: int
    reason: str
    missing_sequences: int


class Rolling:
    def __init__(self):
        self.flow = deque()
        self.returns = deque()
        self.signed = 0
        self.unknown = 0
        self.variance = 0.0
        self.previous = None

    def update(self, event, view, cutoff):
        now = event.ts_event
        while self.flow and self.flow[0][0] <= cutoff:
            _, signed, unknown = self.flow.popleft()
            self.signed -= signed
            self.unknown -= unknown
        while self.returns and self.returns[0][0] <= cutoff:
            _, square = self.returns.popleft()
            self.variance -= square
        side = source = price = None
        if isinstance(event.payload, Trade):
            trade = event.payload
            price = trade.price / USD
            if trade.side != "unknown":
                side, source = (1 if trade.side == "buy" else -1), "feed"
            elif view.quote and 2 * trade.price != view.quote.bid + view.quote.ask:
                side = 1 if 2 * trade.price > view.quote.bid + view.quote.ask else -1
                source = "quote_rule"
            else:
                source = "unknown"
            signed = (side or 0) * trade.size
            unknown = trade.size if side is None else 0
            self.flow.append((now, signed, unknown))
            self.signed += signed
            self.unknown += unknown
        if view.quote and event.kind == "quote":
            if self.previous and self.previous[0] > cutoff:
                last_ts, last_mid = self.previous
                square = math.log(view.mid / last_mid) ** 2
                self.returns.append((last_ts, square))
                self.variance += square
            self.previous = (now, view.mid)
        rv = math.sqrt(max(0, self.variance)) if self.returns else None
        return side, source, price, rv


class ScopeState:
    def __init__(self):
        self.previous = View("missing")
        self.epoch = 0
        self.rolling = Rolling()

    def sample(self, event, session, scope, view, gap, settings, issues):
        prior = self.previous
        stale = prior.quote is not None and event.ts_event > prior.expires
        if stale:
            issues.append(
                QualityIssue(
                    session, event.instrument, scope, event.ts_event, event.sequence, "stale", 0
                )
            )
        if view.status != prior.status and view.status not in ("ok", "stale"):
            issues.append(
                QualityIssue(
                    session, event.instrument, scope, event.ts_event, event.sequence, view.status, 0
                )
            )
        if gap or stale or (prior.quote and not view.quote) or (view.quote and not prior.quote):
            self.epoch += 1
            self.rolling = Rolling()
        self.previous = view
        side, source, price, rv = self.rolling.update(
            event, view, event.ts_event - settings.window_ms * MS
        )
        q = view.quote
        spread = depth = imbalance = mid = microprice = None
        if q:
            depth = q.bid_size + q.ask_size
            spread = (q.ask - q.bid) / USD
            mid = view.mid / USD
            imbalance = (q.bid_size - q.ask_size) / depth
            microprice = (q.ask * q.bid_size + q.bid * q.ask_size) / (depth * USD)
        return WindowFeatures(
            session,
            event.instrument,
            scope,
            event.venue,
            event.sequence,
            event.ts_event,
            event.kind,
            view.status,
            self.epoch,
            view.expires,
            spread,
            depth,
            imbalance,
            mid,
            microprice,
            price,
            side,
            source,
            self.rolling.signed,
            self.rolling.unknown,
            rv,
        )


def replay(events: list[MarketEvent], manifest: DatasetManifest, settings: Settings):
    groups = defaultdict(list)
    for event in events:
        groups[event.session, event.instrument].append(event)
    rows = []
    issues = []
    for (session, symbol), stream in sorted(groups.items()):
        books = {venue: VenueBook() for venue in manifest.venues}
        states = defaultdict(ScopeState)
        for event in stream:
            book = books[event.venue]
            missing = book.apply(
                event, settings.max_quote_age_ms * MS, manifest.sequence_policy == "contiguous"
            )
            if missing or event.kind == "gap":
                issues.append(
                    QualityIssue(
                        session,
                        symbol,
                        event.venue,
                        event.ts_event,
                        event.sequence,
                        "sequence_gap" if missing else "feed_gap",
                        missing,
                    )
                )
            scopes = [(event.venue, book.at(event.ts_event))]
            if len(books) > 1:
                scopes.append(("COMPOSITE", composite(books, event.ts_event)))
            for scope, view in scopes:
                rows.append(
                    states[scope].sample(
                        event,
                        session,
                        scope,
                        view,
                        bool(missing or event.kind == "gap"),
                        settings,
                        issues,
                    )
                )
    return rows, issues
