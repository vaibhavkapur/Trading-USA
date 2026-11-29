#include "ems/replay.hpp"
#include <iostream>
#include <sstream>
#include <string>
#include <utility>

namespace {
using namespace ems;
void require(bool ok, const char *error) {
  if (!ok)
    throw std::invalid_argument(error);
}
void end_line(std::istringstream &row) {
  std::string extra;
  require(!(row >> extra), "unexpected trailing field");
}
void run() {
  std::string line, version, side, strategy;
  require(static_cast<bool>(std::getline(std::cin, line)), "missing mandate");
  std::istringstream header(line);
  ExecutionMandate m{};
  Int limit, horizon, count;
  require(static_cast<bool>(header >> version >> side >> strategy >> m.shares >>
                            m.slots >> horizon >> m.cap_bps >> m.pov_bps >>
                            m.urgency_bps >> m.ttl_slots >> m.max_quote_age_s >>
                            m.impact_mills >> m.fee_mills >> limit >> count),
          "malformed mandate");
  require(version == "EMS1", "unsupported contract version");
  require(side == "buy" || side == "sell", "unknown order side");
  m.side = side == "buy" ? Side::buy : Side::sell;
  require(strategy == "twap" || strategy == "vwap" || strategy == "pov",
          "unknown strategy");
  m.strategy = strategy == "twap"   ? Strategy::twap
               : strategy == "vwap" ? Strategy::vwap
                                    : Strategy::pov;
  if (limit)
    m.limit_mills = limit;
  require(count >= 0 && count <= 10000, "invalid profile size");
  for (Int i = 0; i < count; ++i) {
    Int weight;
    require(static_cast<bool>(header >> weight), "truncated profile");
    m.profile.push_back(weight);
  }
  end_line(header);
  Replay replay(std::move(m), horizon, std::cout);
  Int last = -1;
  while (std::getline(std::cin, line)) {
    std::istringstream row(line);
    MarketVolumeBucket b{};
    int halt, kill;
    require(static_cast<bool>(row >> b.slot >> b.bid_mills >> b.ask_mills >>
                              b.traded_mills >> b.volume >> b.quote_age_s >>
                              halt >> kill),
            "malformed bucket");
    require((halt == 0 || halt == 1) && (kill == 0 || kill == 1),
            "invalid control flag");
    end_line(row);
    b.halted = halt;
    b.kill = kill;
    replay.step(b);
    last = b.slot;
  }
  require(last == horizon, "missing terminal bucket");
}
} // namespace
int main() {
  try {
    run();
  } catch (const std::exception &error) {
    std::cerr << "{\"schema_version\":1,\"error\":\"" << error.what()
              << "\"}\n";
    return 2;
  }
}
