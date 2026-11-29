#include "ems/scheduler.hpp"

using namespace ems;
int main() {
  ExecutionMandate m{
      Side::buy, Strategy::twap, 103, 4, 1000, 500, 0, 2, 30, 2, 1, {}, {}};
  Scheduler twap(m);
  if (twap.next(0, 0).target != 25 || twap.next(2, 0).target != 77 ||
      twap.next(3, 0).target != 103)
    return 1;
  m.urgency_bps = 5000;
  if (Scheduler(m).next(0, 0).target != 64)
    return 1;
  if (release_quantity({2, 77}, {20, 5}) != 52 ||
      release_quantity({1, 51}, {30, 30}) != 0)
    return 1;
  ChildOrder child{1, 1, 3, false};
  if (cancel_due(child, 2, 2) || !cancel_due(child, 3, 2))
    return 1;
  child.cancel_pending = true;
  if (cancel_due(child, 4, 2))
    return 1;
  m.strategy = Strategy::vwap;
  m.profile = {1, 0, 5, 4};
  Scheduler vwap(m);
  if (vwap.next(1, 9000).target != 10 || vwap.next(2, 0).target != 61 ||
      vwap.next(3, 0).target != 103)
    return 1;
  m.strategy = Strategy::pov;
  Scheduler pov(m);
  if (pov.next(0, 0).target != 0 || pov.next(2, 415).target != 20 ||
      pov.next(3, 50000).target != 103)
    return 1;
}
