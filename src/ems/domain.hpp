#pragma once
#include <cstdint>
#include <optional>
#include <stdexcept>
#include <vector>

namespace ems {
using Int = std::int64_t;
constexpr Int basis = 10000;
enum class Side { buy, sell };
enum class Strategy { twap, vwap, pov };

struct ExecutionMandate {
  Side side;
  Strategy strategy;
  Int shares;
  Int slots;
  Int cap_bps;
  Int pov_bps;
  Int urgency_bps;
  Int ttl_slots;
  Int max_quote_age_s;
  Int impact_mills;
  Int fee_mills;
  std::optional<Int> limit_mills;
  std::vector<Int> profile;
};
struct MarketVolumeBucket {
  Int slot;
  Int bid_mills;
  Int ask_mills;
  Int traded_mills; // Tape VWAP for this bucket
  Int volume;
  Int quote_age_s;
  bool halted;
  bool kill;
};
struct ScheduleSlice {
  Int slot, target;
};
struct ChildOrder {
  Int id, born, remaining;
  bool cancel_pending;
};
struct Fill {
  Int child_id, shares, price_mills, fee_mills;
};
struct ExecutionProgress {
  Int filled = 0, pending = 0;
};
class ReplayClock {
  Int last = -1;

public:
  bool advance(Int slot) {
    if (slot <= last || (last == -1 && slot != 0))
      throw std::invalid_argument(
          "clock requires slot zero then strictly increasing slots");
    bool gap = slot - last > 1;
    last = slot;
    return gap;
  }
};
Int bucket_capacity(const ExecutionMandate &m, const MarketVolumeBucket &b);
std::optional<Fill> match(const ExecutionMandate &m,
                          const MarketVolumeBucket &b, const ChildOrder &child,
                          Int capacity);
} // namespace ems
