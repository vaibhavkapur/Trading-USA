#include "ems/scheduler.hpp"
#include <iostream>
#include <string>

// Cumulative targets. The host subtracts confirmed and outstanding quantities.
int main(int argc, char **argv) {
  try {
    if (argc != 4)
      throw std::invalid_argument("usage: ems_plan TWAP|VWAP|POV shares volume");
    ems::ExecutionMandate m{};
    const std::string algo = argv[1];
    if (algo == "TWAP")
      m.strategy = ems::Strategy::twap;
    else if (algo == "VWAP")
      m.strategy = ems::Strategy::vwap;
    else if (algo == "POV")
      m.strategy = ems::Strategy::pov;
    else
      throw std::invalid_argument("unsupported algorithm");
    m.shares = std::stoll(argv[2]);
    m.slots = 3;
    m.profile = {2, 3, 5};
    m.pov_bps = 1000;
    const ems::Scheduler scheduler(m);
    const auto volume = std::stoll(argv[3]);
    if (volume < 0 || volume > 100000000)
      throw std::invalid_argument("invalid volume");
    std::cout << "[";
    for (ems::Int slot = 0; slot < m.slots; ++slot) {
      if (slot)
        std::cout << ",";
      std::cout << scheduler.next(slot, volume * (slot + 1)).target;
    }
    std::cout << "]\n";
  } catch (const std::exception &e) {
    std::cerr << e.what() << "\n";
    return 1;
  }
}
