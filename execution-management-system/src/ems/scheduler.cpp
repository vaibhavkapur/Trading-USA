#include "ems/scheduler.hpp"
#include <algorithm>
#include <numeric>
#include <utility>

namespace ems {
Scheduler::Scheduler(ExecutionMandate config) : mandate(std::move(config)) {
  if (mandate.slots < 1 || mandate.slots > 10000 || mandate.shares < 1 ||
      mandate.shares > 100000000 || mandate.urgency_bps < 0 ||
      mandate.urgency_bps > basis)
    throw std::invalid_argument(
        "invalid schedule horizon, quantity or urgency");
  if (mandate.cap_bps < 0 || mandate.cap_bps > basis || mandate.pov_bps < 0 ||
      mandate.pov_bps > basis)
    throw std::invalid_argument("participation rates must be in [0, 10000]");
  if (mandate.strategy == Strategy::vwap) {
    auto &weights = mandate.profile;
    if (weights.size() != static_cast<size_t>(mandate.slots) ||
        std::any_of(weights.begin(), weights.end(),
                    [](Int w) { return w < 0 || w > 1000000; }))
      throw std::invalid_argument(
          "VWAP requires one bounded historical weight per slot");
    std::partial_sum(weights.begin(), weights.end(), weights.begin());
    if (!weights.back())
      throw std::invalid_argument("VWAP profile sums to zero");
  }
}
ScheduleSlice Scheduler::next(Int slot, Int observed_volume) const {
  if (slot < 0 || slot >= mandate.slots)
    throw std::invalid_argument("decision outside horizon");
  if (observed_volume < 0 || observed_volume > 10000000000000LL)
    throw std::invalid_argument("observed volume outside supported range");
  if (mandate.strategy == Strategy::pov)
    return {slot, std::min(mandate.shares,
                           observed_volume * mandate.pov_bps / basis)};
  if (mandate.strategy == Strategy::vwap)
    return {slot,
            mandate.shares * mandate.profile[slot] / mandate.profile.back()};
  const Int base = mandate.shares * (slot + 1) / mandate.slots;
  const Int advance = (mandate.shares - base) * mandate.urgency_bps / basis;
  return {slot, base + advance};
}
Int release_quantity(const ScheduleSlice &slice,
                     const ExecutionProgress &progress) {
  return std::max<Int>(0, slice.target - progress.filled - progress.pending);
}
bool cancel_due(const ChildOrder &child, Int slot, Int ttl_slots) {
  return !child.cancel_pending && slot - child.born >= ttl_slots;
}
} // namespace ems
