#pragma once
#include "book.hpp"
#include <string_view>

namespace itch {
struct ReplayCheckpoint {
    std::uint64_t messages, bytes, open_orders, skipped, file_hash, state_hash;
};
struct ReplayError : Error {
    std::uint64_t sequence, offset;
    ReplayError(const char *reason, std::uint64_t sequence, std::uint64_t offset)
        : Error(reason), sequence(sequence), offset(offset) {}
};
ReplayCheckpoint replay(std::istream &input, std::ostream *events,
                        std::optional<std::uint64_t> expected_hash = {});
void write_checkpoint(std::ostream &out, const ReplayCheckpoint &checkpoint);
} // namespace itch
