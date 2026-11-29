#pragma once

#include "itch.hpp"
#include <list>
#include <map>
#include <ostream>
#include <unordered_map>
#include <unordered_set>

namespace itch {
struct PriceLevel {
    std::uint64_t shares = 0;
    std::list<OrderRef> queue;
};
using Levels = std::map<Price, PriceLevel>;
struct StockBook {
    std::string symbol;
    Levels bids, asks;
};
struct Quote {
    std::optional<Price> price;
    std::uint64_t shares = 0;
};

class BookState {
  public:
    BookState() = default;
    BookState(const BookState &) = delete;
    BookState &operator=(const BookState &) = delete;
    // Returns true for a displayed-book mutation.
    bool apply(const Message &message);
    void finish() const;
    const std::string &symbol(Locate loc) const;
    std::pair<Quote, Quote> top(Locate loc) const;
    size_t open_orders() const { return orders_.size(); }
    std::uint64_t skipped() const { return skipped_; }
    void write_state(std::ostream &out) const;

  private:
    struct Order {
        Locate loc;
        char side;
        Price price;
        Shares shares;
        std::string mpid;
        std::list<OrderRef>::iterator position;
    };
    std::map<Locate, StockBook> books_;
    std::unordered_set<std::string> symbols_;
    std::unordered_map<OrderRef, Order> orders_;
    char session_ = 0;
    std::uint64_t skipped_ = 0;
    Order &lookup(Locate loc, OrderRef ref);
    void insert(Locate loc, const Add &a);
    void reduce(OrderRef ref, Order &order, Shares qty);
};
} // namespace itch
