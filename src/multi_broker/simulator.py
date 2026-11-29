"""Durable broker-side truth, kept independently from the router's journal."""

import json
import sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path

from .config import CAPABILITIES, MARKET, resource
from .domain import (
    AccountSnapshot,
    Broker,
    BrokerOrderMapping,
    BrokerUnavailable,
    EngineError,
    OrderIntent,
    Report,
)

FRAMES = resource("broker-frames.json", "fixtures")["frames"]


class FixtureBroker:
    def __init__(self, broker: Broker, path: Path):
        self.broker, self.path = broker, path
        with closing(sqlite3.connect(path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS executions(
                broker TEXT, client_id TEXT, intent TEXT, wire TEXT,
                PRIMARY KEY(broker, client_id))""")

    def _frame(self, intent, state, filled, price):
        # Replay the native status frame using this order's identity and execution.
        frame = FRAMES[self.broker][state]
        order_id = f"{self.broker}-{intent.client_order_id}"
        avg = str(price) if filled else "0"
        if self.broker == "ibkr":
            return frame | {"orderId": order_id, "filled": filled, "avgFillPrice": avg}
        if self.broker == "tradier":
            return {
                "order": frame["order"]
                | {"id": order_id, "exec_quantity": filled, "avg_fill_price": avg}
            }
        return frame | {
            "id": order_id,
            "filled_qty": str(filled),
            "filled_avg_price": avg,
        }

    def _decode(self, client_id, frame):
        if self.broker == "ibkr":
            order_id, qty, avg = (
                frame["orderId"],
                frame["filled"],
                frame["avgFillPrice"],
            )
            state = {
                "Submitted": "partially_filled" if qty else "open",
                "Filled": "filled",
                "Inactive": "rejected",
                "Cancelled": "canceled",
            }[frame["status"]]
        elif self.broker == "tradier":
            order = frame["order"]
            order_id, qty, avg, state = (
                order["id"],
                order["exec_quantity"],
                order["avg_fill_price"],
                order["status"],
            )
        else:
            order_id, qty, avg = (
                frame["id"],
                int(frame["filled_qty"]),
                frame["filled_avg_price"],
            )
            state = "open" if frame["status"] == "new" else frame["status"]
        return Report(
            client_order_id=client_id,
            broker=self.broker,
            broker_order_id=order_id,
            filled_quantity=qty,
            filled_value=Decimal(avg) * qty,
            state=state,
            reason="fixture broker rejection" if state == "rejected" else None,
        )

    def submit(self, intent: OrderIntent) -> Report:
        asset = MARKET["instruments"].get(intent.instrument.symbol)
        if (
            not asset
            or asset["asset_class"] != intent.instrument.asset_class
            or not CAPABILITIES[self.broker].supports(intent)
        ):
            raise EngineError(
                "unsupported",
                "Unsupported instrument or order at selected fixture broker",
                422,
            )
        qty, price, scenario = (
            intent.quantity,
            Decimal(asset["price"]),
            asset["scenario"],
        )
        if intent.limit_price is not None:
            marketable = (
                price <= intent.limit_price
                if intent.side == "buy"
                else price >= intent.limit_price
            )
            if not marketable and scenario != "reject":
                scenario = "open"
        filled = {
            "partial": max(1, qty // 2),
            "fill": qty,
            "timeout_after_fill": qty,
        }.get(scenario, 0)
        state = "rejected" if scenario == "reject" else "open"
        if filled:
            state = "filled" if filled == qty else "partially_filled"
        wire = self._frame(intent, state, filled, price)
        with closing(sqlite3.connect(self.path)) as db, db:
            try:
                db.execute(
                    "INSERT INTO executions VALUES(?,?,?,?)",
                    (
                        self.broker,
                        intent.client_order_id,
                        intent.model_dump_json(),
                        json.dumps(wire),
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise BrokerUnavailable(
                    "Duplicate client order ID at fixture broker. Reconcile."
                ) from exc
        if scenario == "timeout_after_fill":
            raise BrokerUnavailable("Connection lost after broker receipt")
        return self._decode(intent.client_order_id, wire)

    def _read(self, db, client_id):
        row = db.execute(
            "SELECT intent, wire FROM executions WHERE broker=? AND client_id=?",
            (self.broker, client_id),
        ).fetchone()
        if row is None:
            raise BrokerUnavailable("Order not found at selected broker")
        return OrderIntent.model_validate_json(row[0]), self._decode(
            client_id, json.loads(row[1])
        )

    def status(self, intent: OrderIntent) -> Report:
        with closing(sqlite3.connect(self.path)) as db:
            stored, report = self._read(db, intent.client_order_id)
            if stored != intent:
                raise BrokerUnavailable("Client ID matches a different broker intent")
            return report

    def cancel(self, intent: OrderIntent, mapping: BrokerOrderMapping) -> Report:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            stored, report = self._read(db, mapping.client_order_id)
            if (
                stored != intent
                or report.broker_order_id != mapping.broker_order_id
                or mapping.broker != self.broker
            ):
                raise BrokerUnavailable("Unexpected broker mapping")
            if report.state in ("filled", "canceled", "rejected"):
                return report
            price = MARKET["instruments"][intent.instrument.symbol]["price"]
            wire = self._frame(intent, "canceled", report.filled_quantity, price)
            db.execute(
                "UPDATE executions SET wire=? WHERE broker=? AND client_id=?",
                (json.dumps(wire), self.broker, mapping.client_order_id),
            )
            return self._decode(mapping.client_order_id, wire)

    def positions(self) -> AccountSnapshot:
        cash = Decimal(MARKET["opening_cash_usd"])
        positions = {}
        with closing(sqlite3.connect(self.path)) as db:
            for payload, frame in db.execute(
                "SELECT intent,wire FROM executions WHERE broker=?", (self.broker,)
            ):
                intent = OrderIntent.model_validate_json(payload)
                report = self._decode(intent.client_order_id, json.loads(frame))
                sign = 1 if intent.side == "buy" else -1
                symbol = intent.instrument.symbol
                positions[symbol] = (
                    positions.get(symbol, 0) + sign * report.filled_quantity
                )
                cash -= sign * report.filled_value
        return AccountSnapshot(
            cash_usd=cash, positions={s: q for s, q in positions.items() if q}
        )
