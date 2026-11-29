#include "ems/domain.hpp"
#include <algorithm>

namespace ems {
Int bucket_capacity(const ExecutionMandate &m, const MarketVolumeBucket &b) {
  if (b.halted || b.kill || b.quote_age_s > m.max_quote_age_s)
    return 0;
  return b.volume * m.cap_bps / basis;
}

std::optional<Fill> match(const ExecutionMandate &m,
                          const MarketVolumeBucket &b, const ChildOrder &child,
                          Int capacity) {
  const bool buy = m.side == Side::buy;
  const Int price =
      buy ? b.ask_mills + m.impact_mills : b.bid_mills - m.impact_mills;
  if (price <= 0)
    throw std::invalid_argument("impact implies nonpositive execution price");
  if (m.limit_mills && (buy ? price > *m.limit_mills : price < *m.limit_mills))
    return std::nullopt;
  const Int qty = std::min(capacity, child.remaining);
  if (!qty)
    return std::nullopt;
  return Fill{child.id, qty, price, qty * m.fee_mills};
}
} // namespace ems
