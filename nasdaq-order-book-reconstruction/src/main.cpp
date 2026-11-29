#include "replay.hpp"
#include <charconv>
#include <fstream>
#include <iostream>

int main(int argc, char **argv) {
    if (argc != 2 && argc != 4) {
        std::cerr << "usage: itch-replay FILE [--expect-hash HEX16]\n";
        return 2;
    }
    std::optional<std::uint64_t> expected;
    if (argc == 4) {
        const std::string_view hex(argv[3]);
        std::uint64_t n = 0;
        auto result = std::from_chars(hex.data(), hex.data() + hex.size(), n, 16);
        if (std::string_view(argv[2]) != "--expect-hash" || hex.size() != 16 ||
            result.ec != std::errc{} || result.ptr != hex.data() + hex.size()) {
            std::cerr << "error\t1\tinvalid_arguments\n";
            return 2;
        }
        expected = n;
    }
    std::ifstream input(argv[1], std::ios::binary);
    if (!input) {
        std::cerr << "error\t1\topen_failed\n";
        return 2;
    }
    try {
        auto checkpoint = itch::replay(input, &std::cout, expected);
        itch::write_checkpoint(std::cout, checkpoint);
        std::cout.flush();
        if (!std::cout) {
            std::cerr << "error\t1\twrite_failed\n";
            return 2;
        }
    } catch (const itch::ReplayError &e) {
        std::cerr << "error\t1\t" << e.what() << '\t' << e.sequence << '\t' << e.offset << '\n';
        return 1;
    }
}
