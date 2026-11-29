#pragma once
#include "ems/scheduler.hpp"
#include <ostream>
#include <string_view>

namespace ems {
class Replay {
  ExecutionMandate mandate;
  Scheduler scheduler;
  ReplayClock clock;
  std::vector<ChildOrder> children;
  ExecutionProgress progress;
  std::ostream &out;
  Int horizon;
  Int observed_volume = 0;
  Int next_id = 1;
  Int previous_target = 0;
  bool killed = false;

  void cancel(const ChildOrder &child, Int slot, std::string_view reason);
  void cancel_all(Int slot, std::string_view reason);
  void match_children(const MarketVolumeBucket &bucket);
  void submit(Int slot, Int qty);

public:
  Replay(ExecutionMandate config, Int horizon, std::ostream &output);
  void step(const MarketVolumeBucket &bucket);
};
} // namespace ems
