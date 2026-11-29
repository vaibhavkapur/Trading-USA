#include "book.hpp"
#include <string_view>

namespace itch {
const std::string &BookState::symbol(Locate loc) const {
    const auto it = books_.find(loc);
    if (it == books_.end())
        throw Error("unknown_locate");
    return it->second.symbol;
}
BookState::Order &BookState::lookup(Locate loc, OrderRef ref) {
    const auto it = orders_.find(ref);
    if (it == orders_.end())
        throw Error("unknown_order");
    if (it->second.loc != loc)
        throw Error("order_locate_mismatch");
    return it->second;
}
void BookState::insert(Locate loc, const Add &a) {
    if (symbol(loc) != a.symbol)
        throw Error("symbol_mismatch");
    if (orders_.contains(a.ref))
        throw Error("duplicate_order");
    auto &stock = books_.at(loc);
    auto &level = (a.side == 'B' ? stock.bids : stock.asks)[a.price];
    level.queue.push_back(a.ref);
    level.shares += a.shares;
    orders_.emplace(a.ref,
                    Order{loc, a.side, a.price, a.shares, a.mpid, std::prev(level.queue.end())});
}
void BookState::reduce(OrderRef ref, Order &order, Shares qty) {
    if (qty > order.shares)
        throw Error("excess_reduction");
    auto &stock = books_.at(order.loc);
    auto &levels = order.side == 'B' ? stock.bids : stock.asks;
    const auto it = levels.find(order.price);
    it->second.shares -= qty;
    order.shares -= qty;
    if (!order.shares) {
        it->second.queue.erase(order.position);
        if (it->second.queue.empty())
            levels.erase(it);
        orders_.erase(ref);
    }
}
bool BookState::apply(const Message &m) {
    const auto loc = m.header.locate;
    if (const auto *event = std::get_if<SessionEvent>(&m.body)) {
        constexpr std::string_view codes = "OSQMEC";
        if (loc || (!session_ && event->code != 'O') ||
            (session_ && codes.find(event->code) <= codes.find(session_)))
            throw Error("invalid_session_transition");
        session_ = event->code;
        return false;
    }
    if (!session_ || session_ == 'C')
        throw Error("outside_session");
    if (const auto *directory = std::get_if<Directory>(&m.body)) {
        if (!loc || books_.contains(loc) || symbols_.contains(directory->symbol))
            throw Error("invalid_directory");
        books_.emplace(loc, StockBook{directory->symbol, {}, {}});
        symbols_.insert(directory->symbol);
        return false;
    }
    if (std::holds_alternative<Skipped>(m.body)) {
        ++skipped_;
        return false;
    }
    if (const auto *a = std::get_if<Add>(&m.body)) {
        insert(loc, *a);
    } else if (const auto *e = std::get_if<Execution>(&m.body)) {
        reduce(e->ref, lookup(loc, e->ref), e->shares);
    } else if (const auto *x = std::get_if<Cancel>(&m.body)) {
        reduce(x->ref, lookup(loc, x->ref), x->shares);
    } else if (const auto *d = std::get_if<Delete>(&m.body)) {
        auto &order = lookup(loc, d->ref);
        reduce(d->ref, order, order.shares);
    } else if (const auto *u = std::get_if<Replace>(&m.body)) {
        auto &order = lookup(loc, u->original);
        Add replacement{u->next, order.side, u->shares, symbol(loc), u->price, order.mpid};
        // Validate and append before retiring the original, including at the same price.
        // Rehashing the order index preserves references to its elements.
        insert(loc, replacement);
        reduce(u->original, order, order.shares);
    } else {
        const auto &name = symbol(loc);
        if (const auto *t = std::get_if<Trade>(&m.body); t && t->symbol != name)
            throw Error("symbol_mismatch");
        return false;
    }
    return true;
}
void BookState::finish() const {
    if (session_ != 'C')
        throw Error("missing_session_close");
}
std::pair<Quote, Quote> BookState::top(Locate loc) const {
    const auto &stock = books_.at(loc);
    auto quote = [](const auto &sides, auto it) -> Quote {
        if (sides.empty())
            return {};
        return {it->first, it->second.shares};
    };
    return {quote(stock.bids, stock.bids.rbegin()), quote(stock.asks, stock.asks.begin())};
}
void BookState::write_state(std::ostream &out) const {
    for (const auto &[loc, stock] : books_) {
        out << "stock\t" << loc << '\t' << stock.symbol << '\n';
        for (const auto *levels : {&stock.bids, &stock.asks})
            for (const auto &[price, level] : *levels)
                for (auto ref : level.queue) {
                    const auto &order = orders_.at(ref);
                    out << order.side << '\t' << price << '\t' << ref << '\t' << order.shares
                        << '\t' << order.mpid << '\n';
                }
    }
}
} // namespace itch
