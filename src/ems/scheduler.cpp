#include "ems/scheduler.hpp"
#include <algorithm>
#include <utility>

namespace ems {
Scheduler::Scheduler(ExecutionMandate config) : mandate(std::move(config)) {
  if (mandate.slots < 1 || mandate.slots > 10000 || mandate.shares < 1 ||
      mandate.shares > 100000000 || mandate.urgency_bps < 0 ||
      mandate.urgency_bps > basis)
    throw std::invalid_argument(
        "invalid schedule horizon, quantity or urgency");
}
ScheduleSlice Scheduler::next(Int slot, Int /*observed_volume*/) const {
  if (slot < 0 || slot >= mandate.slots)
    throw std::invalid_argument("decision outside horizon");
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
