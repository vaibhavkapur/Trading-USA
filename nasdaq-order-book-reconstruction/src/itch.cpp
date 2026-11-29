#include "itch.hpp"
#include <algorithm>
#include <string_view>

namespace itch {
namespace {
// Exact wire lengths are checked before the first field access.
constexpr auto sizes = [] {
    std::array<unsigned, 256> result{};
    for (auto [type, length] :
         {std::pair{'S', 12}, {'R', 39}, {'H', 25}, {'Y', 20}, {'L', 26}, {'V', 35},
          {'W', 12},          {'K', 28}, {'J', 35}, {'h', 21}, {'A', 36}, {'F', 40},
          {'E', 31},          {'C', 36}, {'X', 23}, {'D', 19}, {'U', 35}, {'P', 44},
          {'Q', 40},          {'B', 19}, {'I', 50}, {'N', 20}, {'O', 48}})
        result[static_cast<unsigned char>(type)] = length;
    return result;
}();

template <class T> T number(Bytes b, size_t start, size_t width = sizeof(T)) {
    T value = 0;
    for (auto byte : b.subspan(start, width))
        value = static_cast<T>((value << 8) | byte);
    return value;
}
std::string alpha(Bytes bytes, size_t start, size_t length) {
    const auto field = bytes.subspan(start, length);
    std::string value(field.begin(), field.end());
    if (!std::all_of(value.begin(), value.end(), [](char c) { return c >= ' ' && c <= '~'; }))
        throw Error("invalid_ascii");
    value.erase(value.find_last_not_of(' ') + 1);
    if (value.empty())
        throw Error("empty_identifier");
    return value;
}
Price price(Bytes b, size_t pos) {
    auto p = number<Price>(b, pos);
    if (p > 2000000000)
        throw Error("price_out_of_range");
    return p;
}
Shares quantity(Bytes b, size_t pos) {
    auto qty = number<Shares>(b, pos);
    if (!qty)
        throw Error("zero_shares");
    return qty;
}
char choice(Bytes b, size_t pos, std::string_view allowed) {
    char c = static_cast<char>(b[pos]);
    if (allowed.find(c) == allowed.npos)
        throw Error("invalid_indicator");
    return c;
}
Body body(Bytes b, char type) {
    switch (type) {
    case 'S':
        return SessionEvent{choice(b, 11, "OSQMEC")};
    case 'R':
        return Directory{alpha(b, 11, 8)};
    case 'A':
    case 'F':
        return Add{
            number<OrderRef>(b, 11), choice(b, 19, "BS"), quantity(b, 20),
            alpha(b, 24, 8),         price(b, 32),        type == 'F' ? alpha(b, 36, 4) : ""};
    case 'E':
    case 'C': {
        Execution e{
            number<OrderRef>(b, 11), quantity(b, 19), number<std::uint64_t>(b, 23), true, {}};
        if (type == 'C') {
            e.printable = choice(b, 31, "YN") == 'Y';
            e.price = price(b, 32);
        }
        return e;
    }
    case 'X':
        return Cancel{number<OrderRef>(b, 11), quantity(b, 19)};
    case 'D':
        return Delete{number<OrderRef>(b, 11)};
    case 'U':
        return Replace{number<OrderRef>(b, 11), number<OrderRef>(b, 19), quantity(b, 27),
                       price(b, 31)};
    case 'P':
        choice(b, 19, "BS");
        return Trade{alpha(b, 24, 8), quantity(b, 20), price(b, 32), number<std::uint64_t>(b, 36)};
    case 'Q':
        return Trade{alpha(b, 19, 8), number<std::uint64_t>(b, 11), price(b, 27),
                     number<std::uint64_t>(b, 31)};
    case 'B':
        return Break{number<std::uint64_t>(b, 11)};
    default:
        return Skipped{}; // Only types in sizes can reach this point.
    }
}
} // namespace
Message decode(Bytes b) {
    if (b.empty())
        throw Error("empty_payload");
    auto expected = sizes[b.front()];
    if (!expected)
        throw Error("unknown_type");
    if (expected != b.size())
        throw Error("incorrect_length");
    char type = static_cast<char>(b[0]);
    Header h{type, number<Locate>(b, 1), number<std::uint16_t>(b, 3),
             number<std::uint64_t>(b, 5, 6)};
    if (h.ns >= 86400000000000ULL)
        throw Error("timestamp_out_of_range");
    return {h, body(b, type)};
}

std::optional<Bytes> FrameReader::next() {
    if (ended_)
        return {};
    std::array<std::uint8_t, 2> prefix{};
    input_.read(reinterpret_cast<char *>(prefix.data()), 2);
    if (input_.bad())
        throw Error("read_failed");
    if (input_.gcount() == 0)
        throw Error("missing_terminator");
    if (input_.gcount() != 2)
        throw Error("truncated_length");
    const auto length = number<std::uint16_t>(prefix, 0);
    if (!length) {
        if (input_.peek() != std::char_traits<char>::eof())
            throw Error("trailing_data");
        if (input_.bad())
            throw Error("read_failed");
        ended_ = true;
        offset_ += 2;
        return {};
    }
    if (length > buffer_.size())
        throw Error("oversize_frame");
    input_.read(reinterpret_cast<char *>(buffer_.data()), length);
    if (input_.bad())
        throw Error("read_failed");
    if (input_.gcount() != length)
        throw Error("truncated_payload");
    offset_ += length + 2;
    return Bytes(buffer_.data(), length);
}
} // namespace itch
