#include "itch.hpp"
#include <iostream>
#include <vector>

int main() {
    using namespace itch;
    // Literal bytes exercise endian conversion independently of the generator.
    std::vector<std::uint8_t> b{'C', 1, 2, 3, 4, 0, 1, 2, 3, 4, 5, 1, 2, 3,   4, 5, 6, 7,
                                8,   0, 0, 1, 2, 8, 7, 6, 5, 4, 3, 2, 1, 'N', 0, 1, 2, 3};
    const auto m = decode(b);
    const auto e = std::get<Execution>(m.body);
    if (m.header.locate != 258 || m.header.tracking != 772 || m.header.ns != 0x0102030405 ||
        e.ref != 0x0102030405060708ULL || e.shares != 258 || e.match != 0x0807060504030201ULL ||
        e.printable || e.price != 66051)
        return 1;
    for (size_t n = 0; n < b.size(); ++n) {
        try {
            decode(Bytes(b).first(n));
            return 1;
        } catch (const Error &) {
        }
    }
    for (auto [t, n] : {std::pair{'H', 25},
                        {'Y', 20},
                        {'L', 26},
                        {'V', 35},
                        {'W', 12},
                        {'K', 28},
                        {'J', 35},
                        {'h', 21},
                        {'I', 50},
                        {'N', 20},
                        {'O', 48}}) {
        std::vector<std::uint8_t> bytes(n);
        bytes[0] = t;
        if (!std::holds_alternative<Skipped>(decode(bytes).body))
            return 1;
        bytes.push_back(0);
        try {
            decode(bytes);
            return 1;
        } catch (const Error &) {
        }
    }
    b[0] = '?';
    try {
        decode(b);
        return 1;
    } catch (const Error &) {
    }
}
