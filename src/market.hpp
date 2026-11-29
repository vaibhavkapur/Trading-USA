#pragma once
#include "journal.hpp"
#include "orders.hpp"
#include <optional>
namespace gateway {
class Market {
    SessionJournal &db;
    void queue(const std::string &owner, const FIX::Message &m);
    void apply(const Request &r);
    void publish(const ExecutionReport &r);
    void reject(const FIX::Message &m, const std::string &reason);

  public:
    explicit Market(SessionJournal &db) : db(db) {}
    // Match and enqueue all responses in one transaction.
    void receive(const FIX::Message &m);
};
std::optional<ExecutionReport> lookup(SessionJournal &db, const std::string &client);
bool project(SessionJournal &db, const ExecutionReport &report);
} // namespace gateway
