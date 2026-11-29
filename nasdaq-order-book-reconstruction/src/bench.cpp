#include "book.hpp"
#include <algorithm>
#include <charconv>
#include <chrono>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <vector>

namespace {
using Clock = std::chrono::steady_clock;
using namespace itch;

struct Samples {
    std::uint64_t messages = 0;
    double seconds = 0;
    std::vector<double> latency;
    void report(const char *stage) {
        std::sort(latency.begin(), latency.end());
        auto percentile = [&](size_t p) { return latency[((latency.size() * p + 99) / 100) - 1]; };
        std::cout << stage << '\t' << messages << '\t' << std::fixed << std::setprecision(0)
                  << messages / seconds << '\t' << percentile(50) << '\t' << percentile(95) << '\t'
                  << percentile(99) << '\n';
    }
};

// Throughput and single-event latency use separate passes to isolate clock overhead.
template <class Range, class Function>
void measure(const Range &items, Function process, bool timing_latency, Samples &samples) {
    if (timing_latency) {
        for (const auto &item : items) {
            const auto start = Clock::now();
            process(item);
            samples.latency.push_back(
                std::chrono::duration<double, std::nano>(Clock::now() - start).count());
        }
    } else {
        const auto start = Clock::now();
        for (const auto &item : items)
            process(item);
        samples.seconds += std::chrono::duration<double>(Clock::now() - start).count();
        samples.messages += items.size();
    }
}

void run(std::istream &input, unsigned rounds) {
    std::vector<std::vector<std::uint8_t>> payloads;
    std::vector<Message> messages;
    FrameReader reader(input);
    BookState validation;
    while (auto bytes = reader.next()) {
        payloads.emplace_back(bytes->begin(), bytes->end());
        messages.push_back(decode(*bytes));
        validation.apply(messages.back());
    }
    validation.finish();
    Samples parser, book;
    std::uint64_t checksum = 0;
    for (bool latency : {false, true}) {
        for (unsigned round = 0; round < rounds; ++round) {
            BookState state;
            measure(
                payloads,
                [&](const auto &bytes) {
                    const auto m = decode(bytes);
                    checksum += m.header.ns + m.body.index();
                },
                latency, parser);
            measure(messages, [&](const auto &m) { state.apply(m); }, latency, book);
            state.finish();
            checksum += state.open_orders();
        }
    }
    std::cout << "stage\tmessages\tmessages_per_second\tp50_ns\tp95_ns\tp99_ns\n";
    parser.report("decode");
    book.report("book");
    std::cout << "checksum\t" << checksum << '\n';
}
} // namespace

int main(int argc, char **argv) {
    if (argc < 2 || argc > 3) {
        std::cerr << "usage: itch-bench FILE [ROUNDS]\n";
        return 2;
    }
    unsigned rounds = 5;
    if (argc == 3) {
        std::string_view value(argv[2]);
        auto result = std::from_chars(value.data(), value.data() + value.size(), rounds);
        if (result.ec != std::errc{} || result.ptr != value.data() + value.size() || !rounds)
            return 2;
    }
    std::ifstream file(argv[1], std::ios::binary);
    if (!file)
        return 2;
    try {
        run(file, rounds);
    } catch (const itch::Error &e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
