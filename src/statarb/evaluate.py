from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime
from random import Random

from .config import Config
from .data import ResearchError, Session, snapshot
from .model import ModelVersion, PairCandidate, screen
from .replay import BacktestRun, replay
from .ridge import RidgeFit, fit_ridge


def block_interval(values: list[int], cfg: Config, seed: int) -> tuple[int, int]:
    """Percentile interval for total net P&L, resampling circular blocks of days."""
    rng = Random(seed)
    totals = []
    n = len(values)
    for _ in range(cfg.bootstrap_samples):
        sample = []
        while len(sample) < n:
            start = rng.randrange(n)
            sample.extend(values[(start + j) % n] for j in range(cfg.bootstrap_block))
        totals.append(sum(sample[:n]))
    totals.sort()
    return totals[int(0.025 * (len(totals) - 1))], totals[int(0.975 * (len(totals) - 1))]


def metrics(run: BacktestRun, cfg: Config, seed: int) -> dict:
    days = run.days
    high = cfg.capital_cents
    drawdown = 0
    regimes = {}
    for d in days:
        high = max(high, d.equity_cents)
        drawdown = max(drawdown, high - d.equity_cents)
        bucket = regimes.setdefault(d.regime, {"sessions": 0, "net_pnl_cents": 0})
        bucket["sessions"] += 1
        bucket["net_pnl_cents"] += d.net_pnl_cents
    totals = {
        field: sum(getattr(d, field) for d in days)
        for field in (
            "gross_pnl_cents",
            "net_pnl_cents",
            "borrow_cents",
            "fees_cents",
            "slippage_cents",
            "turnover_cents",
        )
    }
    return {
        **totals,
        "max_drawdown_cents": drawdown,
        "closing_equity_cents": days[-1].equity_cents,
        "peak_gross_exposure_cents": max(d.gross_exposure_cents for d in days),
        "peak_absolute_net_exposure_cents": max(abs(d.net_exposure_cents) for d in days),
        "net_pnl_interval95_cents": block_interval([d.net_pnl_cents for d in days], cfg, seed),
        "events": dict(Counter(d.event for d in days)),
        "by_regime": regimes,
    }


@dataclass(frozen=True)
class Trial:
    run: BacktestRun
    metrics: dict


@dataclass(frozen=True)
class Fold:
    role: str
    formation: tuple[datetime, datetime]
    evaluation: tuple[datetime, datetime]
    universe: tuple[str, ...]
    candidates: list[PairCandidate]
    model: ModelVersion | None
    ridge_fit: RidgeFit | None
    trials: list[Trial]


@dataclass(frozen=True)
class EvaluationReport:
    schema_version: int
    experiment_version: str
    provenance: dict
    configuration: dict
    validation_net_cents: dict[str, int]
    selected_strategy: str
    folds: list[Fold]


def experiment(manifest: dict, tape: list[Session], cfg: Config) -> EvaluationReport:
    if len(tape) != cfg.formation + (cfg.validation_folds + 1) * cfg.evaluation:
        raise ResearchError("configured windows must cover the entire fixture exactly")
    strategies = ["baseline", "ridge"] if cfg.ridge_enabled else ["baseline"]
    scores = dict.fromkeys(strategies, 0)
    folds = []
    for index in range(cfg.validation_folds + 1):
        start = index * cfg.evaluation
        cut = start + cfg.formation
        train = tape[start:cut]
        test = tape[cut : cut + cfg.evaluation]
        holdout = index == cfg.validation_folds
        if holdout:
            # Predeclared baseline wins ties. Holdout performance cannot change this choice.
            winner = max(scores, key=scores.get)
        candidates, model = screen(train, cfg)
        ridge = fit_ridge(train, model, cfg) if model and cfg.ridge_enabled else None
        trials = []
        for name in strategies:
            for multiplier in dict.fromkeys([1, cfg.stress_multiplier]):
                gate = ridge.predict if ridge and name == "ridge" else None
                run = replay(
                    train, test, model, cfg, strategy=name, multiplier=multiplier, gate=gate
                )
                summary = metrics(run, cfg, manifest["seed"] + index)
                trials.append(Trial(run, summary))
                if not holdout and multiplier == 1:
                    scores[name] += summary["net_pnl_cents"]
        folds.append(
            Fold(
                "holdout" if holdout else "validation",
                (train[0].close, train[-1].close),
                (test[0].close, test[-1].close),
                snapshot(train[-1]).symbols,
                candidates,
                model,
                ridge,
                trials,
            )
        )
    return EvaluationReport(
        1, "walk-forward-pairs-v1", manifest, asdict(cfg), scores, winner, folds
    )
