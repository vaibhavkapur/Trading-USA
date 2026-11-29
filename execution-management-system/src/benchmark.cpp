#include "ems/scheduler.hpp"
#include <algorithm>
#include <chrono>
#include <iomanip>
#include <iostream>
#include <string_view>
#include <vector>

namespace {
using namespace ems;
struct Observation {
  Int slot, volume;
};
constexpr int repeats = 128;
constexpr int batches = 101;

template <class Decision>
void measure(std::string_view name,
             const std::vector<Observation> &observations, Decision decide) {
  using Clock = std::chrono::steady_clock;
  std::vector<double> timings;
  Int checksum = 0;
  for (int batch = -5; batch < batches; ++batch) {
    const auto begin = Clock::now();
    for (int i = 0; i < repeats; ++i)
      for (const auto &o : observations)
        checksum += decide(o);
    const auto elapsed =
        std::chrono::duration<double, std::nano>(Clock::now() - begin).count();
    if (batch >= 0)
      timings.push_back(elapsed / (repeats * observations.size()));
  }
  std::sort(timings.begin(), timings.end());
  std::cout << name << ' ' << std::fixed << std::setprecision(2) << timings[50]
            << ' ' << timings[95] << ' ' << checksum << '\n';
}
} // namespace
int main() {
  using namespace ems;
  ExecutionMandate m{
      Side::buy, Strategy::twap, 100000, 390, 2000, 1000, 0, 2, 10, 2, 1, {},
      {}};
  std::vector<Observation> tape;
  Int volume = 0;
  for (Int slot = 0; slot < m.slots; ++slot) {
    tape.push_back({slot, volume});
    volume += 1000 + slot * 37 % 4000;
    m.profile.push_back(1 + slot * 17 % 50);
  }
  std::cout << "case p50_ns_per_decision p95_ns_per_decision checksum\n";
  measure("loop", tape, [](const Observation &o) { return o.slot; });
  for (auto strategy : {Strategy::twap, Strategy::vwap, Strategy::pov}) {
    m.strategy = strategy;
    Scheduler scheduler(m);
    const auto name = strategy == Strategy::twap   ? "twap"
                      : strategy == Strategy::vwap ? "vwap"
                                                   : "pov";
    measure(name, tape, [&](const Observation &o) {
      return scheduler.next(o.slot, o.volume).target;
    });
  }
}
