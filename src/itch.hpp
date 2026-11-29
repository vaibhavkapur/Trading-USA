#pragma once

#include <array>
#include <cstdint>
#include <istream>
#include <optional>
#include <span>
#include <stdexcept>
#include <string>
#include <variant>

namespace itch {
using Bytes = std::span<const std::uint8_t>;
using OrderRef = std::uint64_t;
using Price = std::uint32_t;
using Shares = std::uint32_t;
using Locate = std::uint16_t;

struct Error : std::runtime_error {
    using std::runtime_error::runtime_error;
};

struct Header {
    char type;
    Locate locate;
    std::uint16_t tracking;
    std::uint64_t ns;
};
struct SessionEvent {
    char code;
};
struct Directory {
    std::string symbol;
};
struct Add {
    OrderRef ref;
    char side;
    Shares shares;
    std::string symbol;
    Price price;
    std::string mpid;
};
struct Execution {
    OrderRef ref;
    Shares shares;
    std::uint64_t match;
    bool printable;
    std::optional<Price> price;
};
struct Cancel {
    OrderRef ref;
    Shares shares;
};
struct Delete {
    OrderRef ref;
};
struct Replace {
    OrderRef original, next;
    Shares shares;
    Price price;
};
struct Trade {
    std::string symbol;
    std::uint64_t shares;
    Price price;
    std::uint64_t match;
};
struct Break {
    std::uint64_t match;
};
struct Skipped {};
using Body = std::variant<SessionEvent, Directory, Add, Execution, Cancel, Delete, Replace, Trade,
                          Break, Skipped>;
struct Message {
    Header header;
    Body body;
};
Message decode(Bytes payload);

class FrameReader {
  public:
    explicit FrameReader(std::istream &input) : input_(input) {}
    // Span remains valid until the next read. EOF is legal only after the terminator.
    std::optional<Bytes> next();
    std::uint64_t offset() const { return offset_; }

  private:
    std::istream &input_;
    std::array<std::uint8_t, 50> buffer_;
    std::uint64_t offset_ = 0;
    bool ended_ = false;
};
} // namespace itch
