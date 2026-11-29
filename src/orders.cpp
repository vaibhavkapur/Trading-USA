#include "orders.hpp"
#include <algorithm>
#include <charconv>
#include <sstream>
#include <vector>
namespace gateway {
static int integer(const std::string &s, int maximum) {
    int n{};
    auto [p, ec] = std::from_chars(s.data(), s.data() + s.size(), n);
    if (ec != std::errc{} || p != s.data() + s.size() || s.front() < '0' || n > maximum)
        throw std::invalid_argument("invalid unsigned number: " + s);
    return n;
}
int shares(const std::string &value) { return integer(value, 1000000); }
int cents(const std::string &value) {
    auto dot = value.find('.');
    auto whole = integer(value.substr(0, dot), 999999);
    if (dot == std::string::npos)
        return whole * 100;
    auto fraction = value.substr(dot + 1);
    if (fraction.empty() || fraction.size() > 2)
        throw std::invalid_argument("expected cents: " + value);
    return whole * 100 + integer(fraction, 99) * (fraction.size() == 1 ? 10 : 1);
}
std::string price(int n) {
    return std::to_string(n / 100) + "." + (n % 100 < 10 ? "0" : "") + std::to_string(n % 100);
}
static void identifier(const std::string &s) {
    if (s.empty() || s.size() > 32 ||
        s.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-") !=
            std::string::npos)
        throw std::invalid_argument("invalid identifier");
}
static Identity who(std::string id, std::string symbol, std::string side) {
    identifier(id);
    identifier(symbol);
    if (side != "1" && side != "2")
        throw std::invalid_argument("unsupported side");
    return {id, symbol, side};
}
static Limit limit(const std::string &q, const std::string &p) {
    Limit result{shares(q), cents(p)};
    if (!result.shares || !result.cents)
        throw std::invalid_argument("quantity and price must be positive");
    return result;
}
Request parse_command(const std::string &line) {
    std::istringstream in(line);
    std::vector<std::string> t;
    for (std::string word; in >> word;)
        t.push_back(word);
    if (t.size() < 2 || t[0] != "v1")
        throw std::invalid_argument("expected v1 order command");
    bool is_new = t[1] == "NEW", cancel = t[1] == "CANCEL", replace = t[1] == "REPLACE";
    if (!(is_new && t.size() == 7) && !(cancel && t.size() == 7) && !(replace && t.size() == 8))
        throw std::invalid_argument("invalid command or field count");
    size_t symbol = is_new ? 3 : 4;
    auto client = who(t[2], t[symbol],
                      t[symbol + 1] == "BUY"    ? "1"
                      : t[symbol + 1] == "SELL" ? "2"
                                                : "");
    if (is_new)
        return NewOrderSingle{client, limit(t[5], t[6])};
    identifier(t[3]);
    if (cancel)
        return CancelRequest{client, t[3], shares(t[6])};
    return ReplaceRequest{client, t[3], limit(t[6], t[7])};
}
FIX::Message message(const std::string &type) {
    FIX::Message m;
    m.getHeader().setField(8, "FIX.4.4");
    m.getHeader().setField(35, type);
    return m;
}
std::string optional(const FIX::Message &m, int tag) {
    return m.isSetField(tag) ? m.getField(tag) : "";
}
FIX::Message translate(const Request &request) {
    return std::visit(
        [](const auto &r) {
            using T = std::decay_t<decltype(r)>;
            auto m = message(std::is_same_v<T, NewOrderSingle>  ? "D"
                             : std::is_same_v<T, CancelRequest> ? "F"
                                                                : "G");
            m.setField(11, r.client.id);
            m.setField(55, r.client.symbol);
            m.setField(54, r.client.side);
            m.setField(60, FIX::UtcTimeStampConvertor::convert(FIX::UtcTimeStamp::now(), 3));
            if constexpr (!std::is_same_v<T, NewOrderSingle>)
                m.setField(41, r.original);
            if constexpr (!std::is_same_v<T, CancelRequest>) {
                m.setField(38, std::to_string(r.limit.shares));
                m.setField(40, "2");
                m.setField(44, price(r.limit.cents));
            } else
                m.setField(38, std::to_string(r.quantity));
            return m;
        },
        request);
}
Request decode_request(const FIX::Message &m) {
    const auto &type = m.getHeader().getField(35);
    auto client = who(m.getField(11), m.getField(55), m.getField(54));
    m.getField(60);
    if (type != "D")
        identifier(m.getField(41));
    // Reject unimplemented instructions, including alternative quantity or execution constraints.
    for (const auto &f : m) {
        switch (f.getTag()) {
        case 11:
        case 41:
        case 55:
        case 54:
        case 60:
        case 38:
            break;
        case 40:
        case 44:
            if (type != "F")
                break;
            [[fallthrough]];
        default:
            throw std::invalid_argument("unsupported order field " + std::to_string(f.getTag()));
        }
    }
    if (type == "F")
        return CancelRequest{client, m.getField(41), shares(m.getField(38))};
    if (m.getField(40) != "2")
        throw std::invalid_argument("only LIMIT orders supported");
    auto l = limit(m.getField(38), m.getField(44));
    if (type == "D")
        return NewOrderSingle{client, l};
    if (type == "G")
        return ReplaceRequest{client, m.getField(41), l};
    throw FIX::UnsupportedMessageType();
}
FIX::Message ExecutionReport::encode() const {
    auto m = message("8");
    m.setField(37, order_id);
    m.setField(17, exec_id);
    m.setField(150, type);
    m.setField(39, status);
    m.setField(11, client.id);
    m.setField(55, client.symbol);
    m.setField(54, client.side);
    if (quantity > 0 || type != "8")
        m.setField(38, std::to_string(quantity));
    m.setField(14, std::to_string(cumulative));
    m.setField(151, std::to_string(leaves));
    m.setField(6, price(average_cents));
    if (!original.empty())
        m.setField(41, original);
    if (last_shares) {
        m.setField(32, std::to_string(last_shares));
        m.setField(31, price(last_cents));
    }
    if (!reason.empty())
        m.setField(58, reason);
    return m;
}
ExecutionReport ExecutionReport::decode(const FIX::Message &m) {
    return {m.getField(37),
            m.getField(17),
            m.getField(150),
            m.getField(39),
            {m.getField(11), m.getField(55), m.getField(54)},
            optional(m, 41),
            m.getField(150) == "8" && !m.isSetField(38) ? 0 : shares(m.getField(38)),
            shares(m.getField(14)),
            shares(m.getField(151)),
            cents(m.getField(6)),
            m.isSetField(32) ? shares(m.getField(32)) : 0,
            m.isSetField(31) ? cents(m.getField(31)) : 0,
            optional(m, 58)};
}
} // namespace gateway
