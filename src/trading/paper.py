"""Local immediate-or-cancel limit matching. Called inside the desk's transaction."""

from decimal import Decimal

from .domain import Account, ExecutionEvent, Positions
from .tools import ACCOUNT, POSITIONS


def apply_fills(db, evidence):
    cash_delta = Decimal(0)
    shares_delta = {}
    for row in db.execute("SELECT symbol,side,receipt FROM orders ORDER BY rowid"):
        event = ExecutionEvent.model_validate_json(row["receipt"])
        if event.status != "filled":
            continue
        signed = event.filled_qty if row["side"] == "buy" else -event.filled_qty
        shares_delta[row["symbol"]] = shares_delta.get(row["symbol"], 0) + signed
        cash_delta -= signed * event.fill_price
    result = []
    for item in evidence:
        data = item.data
        if item.status == "fresh" and item.tool in (ACCOUNT, POSITIONS):
            if item.tool == ACCOUNT:
                data = Account(cash=data.cash + cash_delta)
            else:
                held = data.holdings.copy()
                for symbol, delta in shares_delta.items():
                    held[symbol] = held.get(symbol, 0) + delta
                data = Positions(holdings=held)
            item = item.model_copy(
                update={"source": item.source + "+paper-ledger", "data": data}
            )
        result.append(item)
    return result


def receipt(db, key):
    return db.execute("SELECT * FROM orders WHERE id=?", (key,)).fetchone()


def observed(row):
    if row["acknowledged"]:
        return ExecutionEvent.model_validate_json(row["receipt"])
    return ExecutionEvent(
        client_order_id=row["id"], status="unknown", filled_qty=None, fill_price=None
    )


def match(db, key, proposal, quote, lose_ack=False):
    price = quote.ask if proposal.side == "buy" else quote.bid
    crosses = (
        proposal.limit >= price if proposal.side == "buy" else proposal.limit <= price
    )
    result = ExecutionEvent(
        client_order_id=key,
        status="filled" if crosses else "cancelled",
        filled_qty=proposal.qty if crosses else 0,
        fill_price=price if crosses else None,
    )
    db.execute(
        "INSERT INTO orders VALUES (?,?,?,?,?)",
        (
            key,
            proposal.symbol,
            proposal.side,
            result.model_dump_json(),
            int(not lose_ack),
        ),
    )
    return observed(receipt(db, key))
