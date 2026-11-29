#include "market.hpp"
#include <algorithm>
namespace gateway {
namespace {
std::string fingerprint(const FIX::Message &m) {
    std::string body;
    m.calculateString(body);
    return m.getHeader().getField(35) + "|" + body;
}
void snapshot(SessionJournal &db, const ExecutionReport &r) {
    if (r.type == "0" || r.type == "5" || r.type == "4" || r.type == "8")
        db.query("INSERT INTO aliases VALUES(?,?)", {r.client.id, r.order_id});
    if (r.type == "0" || r.type == "8")
        db.query("INSERT INTO orders VALUES(?,?)", {r.order_id, r.encode().toString()});
    else
        db.query("UPDATE orders SET wire=? WHERE root=?", {r.encode().toString(), r.order_id});
}
} // namespace
std::optional<ExecutionReport> lookup(SessionJournal &db, const std::string &id) {
    auto rows = db.query("SELECT wire FROM orders JOIN aliases USING(root) WHERE client=?", {id});
    if (rows.empty())
        return {};
    return ExecutionReport::decode(FIX::Message(rows[0][0]));
}
void Market::queue(const std::string &owner, const FIX::Message &m) {
    db.query("INSERT INTO replies(owner,wire,pending) VALUES(?,?,1)", {owner, m.toString()});
}
void Market::publish(const ExecutionReport &r) {
    snapshot(db, r);
    queue(r.client.id, r.encode());
}
void Market::apply(const Request &request) {
    auto r = std::visit(
        [&](const auto &cmd) -> ExecutionReport {
            using T = std::decay_t<decltype(cmd)>;
            if (cmd.client.symbol != "XYZ")
                throw std::invalid_argument("unknown symbol");
            if constexpr (std::is_same_v<T, NewOrderSingle>) {
                return {"O-" + cmd.client.id,
                        cmd.client.id + "-ACK",
                        "0",
                        "0",
                        cmd.client,
                        "",
                        cmd.limit.shares,
                        0,
                        cmd.limit.shares,
                        0,
                        0,
                        0,
                        ""};
            } else {
                auto prev = lookup(db, cmd.original);
                if (!prev)
                    throw std::invalid_argument("unknown original ID");
                if (prev->leaves == 0 || prev->client.id != cmd.original)
                    throw std::invalid_argument("terminal or superseded original ID");
                if (prev->client.symbol != cmd.client.symbol ||
                    prev->client.side != cmd.client.side)
                    throw std::invalid_argument("symbol or side mismatch");
                auto updated = *prev;
                updated.client = cmd.client;
                updated.original = cmd.original;
                updated.exec_id = cmd.client.id + "-ACK";
                updated.last_shares = updated.last_cents = 0;
                if constexpr (std::is_same_v<T, CancelRequest>) {
                    if (cmd.quantity != prev->quantity)
                        throw std::invalid_argument("cancel quantity must equal current OrderQty");
                    updated.type = updated.status = "4";
                    updated.leaves = 0;
                } else {
                    if (cmd.limit.shares <= prev->cumulative)
                        throw std::invalid_argument("replacement must exceed CumQty");
                    updated.type = "5";
                    updated.quantity = cmd.limit.shares;
                    updated.leaves = updated.quantity - updated.cumulative;
                }
                return updated;
            }
        },
        request);
    publish(r);
    std::visit(
        [&](const auto &cmd) {
            if constexpr (!std::is_same_v<std::decay_t<decltype(cmd)>, CancelRequest>) {
                bool buy = cmd.client.side == "1";
                int quote = buy ? 10000 : 9990;
                if (buy ? cmd.limit.cents < quote : cmd.limit.cents > quote)
                    return;
                r.type = "F";
                r.exec_id = cmd.client.id + "-FILL";
                r.last_shares = std::min(40, r.leaves);
                r.last_cents = r.average_cents = quote;
                r.leaves -= r.last_shares;
                r.cumulative += r.last_shares;
                r.status = r.leaves ? "1" : "2";
                publish(r);
            }
        },
        request);
}
void Market::reject(const FIX::Message &m, const std::string &reason) {
    auto type = m.getHeader().getField(35);
    auto id = m.getField(11);
    if (type == "D") {
        int q = 0;
        if (m.isSetField(38)) {
            try {
                q = shares(m.getField(38));
            } catch (const std::invalid_argument &) {
            }
        }
        ExecutionReport r{"R-" + id,
                          id + "-REJECT",
                          "8",
                          "8",
                          {id, m.getField(55), m.getField(54)},
                          "",
                          q,
                          0,
                          0,
                          0,
                          0,
                          0,
                          reason};
        publish(r);
    } else {
        auto prev = lookup(db, m.getField(41));
        auto out = message("9");
        out.setField(11, id);
        out.setField(41, m.getField(41));
        out.setField(37, prev ? prev->order_id : "NONE");
        out.setField(39, prev ? prev->status : "8");
        out.setField(434, type == "F" ? "1" : "2");
        out.setField(102, prev ? "99" : "1");
        out.setField(58, reason);
        queue(id, out);
    }
}
void Market::receive(const FIX::Message &m) {
    auto type = m.getHeader().getField(35);
    if (type != "D" && type != "F" && type != "G")
        throw FIX::UnsupportedMessageType();
    const auto &id = m.getField(11);
    auto business = m;
    business.removeField(60); // A retried OMS command receives a fresh TransactTime.
    const auto signature = fingerprint(business);
    Transaction tx(db);
    auto rows = db.query("SELECT fingerprint FROM requests WHERE id=?", {id});
    if (rows.empty()) {
        db.query("INSERT INTO requests VALUES(?,?)", {id, signature});
        try {
            apply(decode_request(m));
        } catch (const std::invalid_argument &e) {
            reject(m, e.what());
        }
    } else if (rows[0][0] == signature) {
        db.query("UPDATE replies SET pending=1 WHERE owner=?", {id});
    } else {
        auto out = message("j");
        out.setField(372, type);
        out.setField(379, id);
        out.setField(380, "0");
        out.setField(58, "ClOrdID reused with different instructions");
        db.query("INSERT INTO replies(owner,wire,pending) VALUES(NULL,?,1)", {out.toString()});
    }
    tx.commit();
}
bool project(SessionJournal &db, const ExecutionReport &r) {
    Transaction tx(db);
    auto signature = fingerprint(r.encode());
    auto seen = db.query("SELECT fingerprint FROM executions WHERE exec=?", {r.exec_id});
    if (!seen.empty()) {
        if (seen[0][0] != signature)
            throw std::runtime_error("conflicting ExecID: " + r.exec_id);
        tx.commit();
        return false;
    }
    if ((r.type != "F" && (r.last_shares || r.last_cents)) ||
        (r.cumulative == 0 && r.average_cents))
        throw std::runtime_error("unexpected fill economics: " + r.exec_id);
    auto prev = lookup(db, r.type == "4" || r.type == "5" ? r.original : r.client.id);
    bool valid = false;
    if (r.type == "0" || r.type == "8") {
        valid = !prev && r.cumulative == 0 && r.type == r.status &&
                (r.type == "0" ? r.quantity > 0 && r.leaves == r.quantity : r.leaves == 0);
    } else if (prev && prev->order_id == r.order_id && prev->leaves > 0 &&
               prev->client.side == r.client.side && prev->client.symbol == r.client.symbol) {
        if (r.type == "F")
            valid = prev->client.id == r.client.id && r.last_shares > 0 && r.last_cents > 0 &&
                    r.average_cents == r.last_cents &&
                    (!prev->cumulative || prev->average_cents == r.average_cents) &&
                    r.quantity == prev->quantity &&
                    r.cumulative == prev->cumulative + r.last_shares &&
                    r.leaves == r.quantity - r.cumulative && r.status == (r.leaves ? "1" : "2");
        if (r.type == "4" || r.type == "5")
            valid =
                prev->client.id == r.original && r.cumulative == prev->cumulative &&
                r.average_cents == prev->average_cents &&
                (r.type == "4" ? r.status == "4" && r.leaves == 0 && r.quantity == prev->quantity
                               : r.status == prev->status && r.leaves > 0 &&
                                     r.leaves == r.quantity - r.cumulative);
    }
    if (!valid)
        throw std::runtime_error("invalid execution transition: " + r.exec_id);
    db.query("INSERT INTO executions VALUES(?,?)", {r.exec_id, signature});
    snapshot(db, r);
    tx.commit();
    return true;
}
} // namespace gateway
