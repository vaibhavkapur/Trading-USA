#pragma once
#include "ems/domain.hpp"

namespace ems {
class Scheduler {
  ExecutionMandate mandate;

public:
  explicit Scheduler(ExecutionMandate config);
  ScheduleSlice next(Int slot, Int observed_volume) const;
};
Int release_quantity(const ScheduleSlice &slice,
                     const ExecutionProgress &progress);
bool cancel_due(const ChildOrder &child, Int slot, Int ttl_slots);
} // namespace ems
