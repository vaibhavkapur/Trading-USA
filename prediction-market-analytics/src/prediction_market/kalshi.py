"""Opt-in Kalshi v2 demo catalog metadata. A catalog update is not a book timestamp."""

import time
from datetime import UTC, datetime, timedelta
from typing import Literal

import httpx
from pydantic import BaseModel, ValidationError

from .domain import Instant, Record, Text

URL = "https://external-api.demo.kalshi.co/trade-api/v2/markets"


class CatalogError(RuntimeError):
    pass


class RemoteMarket(BaseModel):
    ticker: Text
    event_ticker: Text
    market_type: Text
    status: Text
    close_time: Instant
    updated_time: Instant


class RemotePage(BaseModel):
    markets: list[RemoteMarket]
    cursor: str


class CatalogMarket(Record):
    ticker: Text
    event_id: Text
    close_at: Instant
    updated_at: Instant
    state: Literal["active", "stale", "closed", "clock_skew"]


class CatalogResult(Record):
    schema_version: Literal[1] = 1
    source: str = URL
    retrieved_at: Instant
    markets: list[CatalogMarket]
    pages: int
    next_cursor: str
    skipped_nonbinary: int


def _page(client, params, sleep):
    for attempt in range(3):
        response = client.get(URL, params=params, follow_redirects=False)
        if response.status_code != 429:
            response.raise_for_status()
            return RemotePage.model_validate_json(response.content)
        if attempt == 2:
            break
        retry = response.headers.get("Retry-After")
        if retry is None:
            delay = 2**attempt
        elif (
            retry.isascii() and retry.isdigit() and len(retry) <= 2 and int(retry) <= 30
        ):
            delay = int(retry)
        else:
            raise CatalogError("rate limited; retry later per Retry-After")
        sleep(delay)
    raise CatalogError("rate limited after three attempts; retry later")


def catalog(
    client: httpx.Client,
    series: str,
    max_pages: int = 5,
    cursor: str = "",
    *,
    clock=lambda: datetime.now(UTC),
    sleep=time.sleep,
) -> CatalogResult:
    if not series.strip() or not 1 <= max_pages <= 100:
        raise CatalogError("supply a series and a page budget between 1 and 100")
    seen_cursors = {cursor}
    rows = {}
    skipped = 0
    try:
        for number in range(1, max_pages + 1):
            params = {"status": "open", "series_ticker": series, "limit": 100}
            if cursor:
                params["cursor"] = cursor
            page = _page(client, params, sleep)
            for market in page.markets:
                if market.market_type != "binary":
                    skipped += 1
                    continue
                rows[market.ticker] = market
            cursor = page.cursor
            if not cursor:
                break
            if cursor in seen_cursors:
                raise CatalogError("repeated pagination cursor")
            seen_cursors.add(cursor)
    except (httpx.HTTPError, ValidationError) as exc:
        raise CatalogError(
            f"demo catalog rejected ({type(exc).__name__}): {exc}"
        ) from exc
    now = clock()
    markets = []
    for row in sorted(rows.values(), key=lambda r: r.ticker):
        state = "active"
        if row.close_time <= now or row.status not in ("active", "open"):
            state = "closed"
        elif row.updated_time > now:
            state = "clock_skew"
        elif now - row.updated_time > timedelta(days=1):
            state = "stale"
        markets.append(
            CatalogMarket(
                ticker=row.ticker,
                event_id=row.event_ticker,
                close_at=row.close_time,
                updated_at=row.updated_time,
                state=state,
            )
        )
    return CatalogResult(
        retrieved_at=now,
        markets=markets,
        pages=number,
        next_cursor=cursor,
        skipped_nonbinary=skipped,
    )
