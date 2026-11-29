from dataclasses import dataclass

from .domain import DataError, MarketEvent, Quote


@dataclass(frozen=True)
class View:
    status: str
    quote: Quote | None = None
    expires: int = 0

    @property
    def mid(self):
        return (self.quote.bid + self.quote.ask) / 2 if self.quote else None


@dataclass
class VenueBook:
    last_sequence: int | None = None
    halted: bool = False
    current: View = View("missing")

    def apply(self, event: MarketEvent, age: int, contiguous: bool):
        missing = 0
        if contiguous and self.last_sequence is not None:
            missing = event.sequence - self.last_sequence - 1
            if missing < 0:
                raise DataError(
                    f"duplicate or reversed sequence at {event.instrument}/{event.venue}/{event.sequence}"
                )
        self.last_sequence = event.sequence
        if missing or event.kind == "gap":
            self.current = View("gap")
        if event.kind == "halt":
            self.halted = True
        elif event.kind == "resume":
            self.halted = False
            self.current = View("awaiting_quote")
        elif isinstance(event.payload, Quote) and not self.halted:
            quote = event.payload
            valid = quote.status in ("ok", "locked")
            self.current = View(quote.status, quote if valid else None, event.ts_event + age)
        return missing

    def at(self, ts):
        if self.halted:
            return View("halted")
        if self.current.quote and ts > self.current.expires:
            return View("stale")
        return self.current


def composite(books, ts):
    views = [book.at(ts) for book in books.values()]
    for view in views:
        if not view.quote:
            return View(view.status)
    bid = max(view.quote.bid for view in views)
    ask = min(view.quote.ask for view in views)
    quote = Quote(
        bid,
        ask,
        sum(v.quote.bid_size for v in views if v.quote.bid == bid),
        sum(v.quote.ask_size for v in views if v.quote.ask == ask),
    )
    if quote.status == "crossed":
        return View("crossed")
    return View(quote.status, quote, min(view.expires for view in views))
