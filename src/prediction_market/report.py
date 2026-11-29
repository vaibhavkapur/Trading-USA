from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Literal

from .domain import Event, Instant, Policy, Provenance, Record, Replay
from .evaluation import Evaluation, evaluate
from .observations import MarketView, market_views


class ConsistencyCheck(Record):
    event_id: str
    status: Literal["consistent", "outside_bounds", "insufficient_data"]
    bid_sum_usd: Decimal | None = None
    ask_sum_usd: Decimal | None = None


class Report(Record):
    schema_version: Literal[1] = 1
    as_of: Instant
    provenance: Provenance
    replay_sha256: str
    policy: Policy
    events: list[Event]
    markets: list[MarketView]
    evaluation: Evaluation
    consistency: list[ConsistencyCheck]


def consistency(
    events: list[Event], markets: list[MarketView]
) -> list[ConsistencyCheck]:
    grouped = defaultdict(list)
    for m in markets:
        grouped[m.contract.event_id].append(m)
    checks = []
    for event in events:
        if not event.exhaustive_exclusive:
            continue
        members = grouped[event.id]
        outcomes = [m.resolution.outcome if m.resolution else None for m in members]
        if outcomes.count("yes") > 1 or (outcomes and all(o == "no" for o in outcomes)):
            raise ValueError(
                f"contradictory settlements in exhaustive event {event.id}"
            )
        forecasts = [m.forecast for m in members]
        if len({f.cutoff for f in forecasts}) != 1 or any(
            f.warnings for f in forecasts
        ):
            checks.append(
                ConsistencyCheck(event_id=event.id, status="insufficient_data")
            )
            continue
        bids = sum(f.quote.yes_bid for f in forecasts)
        asks = sum(f.quote.yes_ask for f in forecasts)
        status = "consistent" if bids <= 1 <= asks else "outside_bounds"
        checks.append(
            ConsistencyCheck(
                event_id=event.id, status=status, bid_sum_usd=bids, ask_sum_usd=asks
            )
        )
    return checks


def default_file(folder: str, name: str) -> Path:
    package = Path(__file__).resolve().parent
    installed = package / "data" / name
    return installed if installed.is_file() else package.parents[1] / folder / name


def load_report(fixture: Path | None = None, config: Path | None = None) -> Report:
    content = (fixture or default_file("fixtures", "replay.json")).read_bytes()
    replay = Replay.model_validate_json(content)
    policy = Policy.model_validate_json(
        (config or default_file("config", "policy.json")).read_bytes()
    )
    views = market_views(replay, policy)
    return Report(
        as_of=replay.as_of,
        provenance=replay.provenance,
        replay_sha256=sha256(content).hexdigest(),
        policy=policy,
        events=replay.events,
        markets=views,
        consistency=consistency(replay.events, views),
        evaluation=evaluate(views, policy),
    )
