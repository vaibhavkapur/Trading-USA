#pragma once
#include <quickfix/Message.h>
#include <string>
#include <variant>

namespace gateway {
struct Identity {
    std::string id, symbol, side;
};
struct Limit {
    int shares;
    int cents;
};
struct NewOrderSingle {
    Identity client;
    Limit limit;
};
struct CancelRequest {
    Identity client;
    std::string original;
    int quantity;
};
struct ReplaceRequest {
    Identity client;
    std::string original;
    Limit limit;
};
using Request = std::variant<NewOrderSingle, CancelRequest, ReplaceRequest>;
Request parse_command(const std::string &line);
Request decode_request(const FIX::Message &message);
FIX::Message translate(const Request &request);
std::string price(int cents);
int shares(const std::string &value);
int cents(const std::string &value);
FIX::Message message(const std::string &type);
std::string optional(const FIX::Message &m, int tag);
struct ExecutionReport {
    std::string order_id, exec_id, type, status;
    Identity client;
    std::string original;
    int quantity, cumulative, leaves, average_cents;
    int last_shares = 0, last_cents = 0;
    std::string reason;
    FIX::Message encode() const;
    static ExecutionReport decode(const FIX::Message &m);
};
} // namespace gateway
