"""Loaded by the pinned LEAN engine inside its offline Docker container."""

import json
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from AlgorithmImports import (
    ConstantFeeModel,
    DataNormalizationMode,
    OrderStatus,
    QCAlgorithm,
    Resolution,
    TimeZones,
)
from signals import target


class CentSlippage:
    def __init__(self, bps):
        self.rate = Decimal(bps) / 10000

    def get_slippage_approximation(self, asset, order):
        price = Decimal(str(asset.price))
        factor = 1 + self.rate if order.quantity > 0 else 1 - self.rate
        slipped = max(
            Decimal("0.01"),
            (price * factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
        )
        return float(abs(slipped - price))


class FixtureAlgorithm(QCAlgorithm):
    def initialize(self):
        cfg = json.loads(Path("/Algorithm/input.json").read_text())
        self.cfg = cfg
        first, end = date.fromisoformat(cfg["first"]), date.fromisoformat(cfg["end"])
        self.start = date.fromisoformat(cfg["start"])
        self.set_time_zone(TimeZones.NEW_YORK)
        self.set_start_date(first.year, first.month, first.day)
        self.set_end_date(end.year, end.month, end.day)
        self.set_cash(float(cfg["initial_cash_usd"]))
        self.set_benchmark(lambda t: 1.0)
        equity = self.add_equity(
            cfg["symbol"],
            Resolution.MINUTE,
            fill_forward=False,
            data_normalization_mode=DataNormalizationMode.RAW,
        )
        self.asset = equity
        equity.set_fee_model(ConstantFeeModel(float(cfg["fee_usd"]), "USD"))
        self.slip = CentSlippage(cfg["slippage_bps"])
        equity.set_slippage_model(self.slip)
        self.closes = []
        self.points = []
        self.fills = []
        self.desired = None
        self.signal_time = None

    def on_data(self, data):
        bar = data.bars.get(self.asset.symbol)
        if bar is None:
            return
        px = Decimal(str(bar.close))
        clock = self.time.strftime("%H:%M")
        cfg = self.cfg
        if clock == "09:31":
            if self.desired is None or self.desired == self.asset.invested:
                return
            if self.desired:
                price = max(
                    Decimal("0.01"),
                    (px * (1 + self.slip.rate)).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    ),
                )
                qty = max(
                    0,
                    int(
                        (Decimal(str(self.portfolio.cash)) - Decimal(cfg["fee_usd"]))
                        // price
                    ),
                )
            else:
                qty = -int(self.asset.holdings.quantity)
            if qty:
                ticket = self.market_order(self.asset.symbol, qty)
                if ticket.status != OrderStatus.FILLED:
                    raise RuntimeError(f"unfilled fixture order: {ticket.status}")
        else:
            self.closes.append(px)
            self.closes = self.closes[-cfg["lookback"] :]
            if self.time.date() < self.start:
                return
            self.signal_time = self.utc_time.isoformat()
            self.points.append(
                {
                    "timestamp_utc": self.signal_time,
                    "cash_usd": str(self.portfolio.cash),
                    "quantity": int(self.asset.holdings.quantity),
                    "equity_usd": str(self.portfolio.total_portfolio_value),
                }
            )
            self.desired = target(
                cfg["strategy"],
                self.closes,
                cfg["lookback"],
                cfg["entry_discount_bps"],
                self.asset.invested,
            )

    def on_order_event(self, event):
        if event.status == OrderStatus.FILLED:
            self.fills.append(
                {
                    "signal_utc": self.signal_time,
                    "fill_utc": event.utc_time.isoformat(),
                    "quantity": int(event.fill_quantity),
                    "price_usd": str(event.fill_price),
                    "fee_usd": str(event.order_fee.value.amount),
                    "reason": "signal",
                }
            )

    def on_end_of_algorithm(self):
        Path("/Results/normalized.json").write_text(
            json.dumps(
                {"schema_version": 1, "trades": self.fills, "equity": self.points}
            )
        )
