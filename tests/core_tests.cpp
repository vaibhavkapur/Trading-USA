#include "ems/domain.hpp"
#include <cstdlib>
#include <iostream>

using namespace ems;
void check(bool condition, const char *message) {
  if (!condition) {
    std::cerr << message << '\n';
    std::exit(1);
  }
}
int main() {
  ExecutionMandate m{
      Side::buy, Strategy::twap, 100, 4, 1000, 500, 0, 1, 30, 2, 1, {}, {}};
  MarketVolumeBucket b{1, 10000, 10010, 10005, 219, 0, false, false};
  ChildOrder child{1, 0, 100, false};
  auto fill = match(m, b, child, bucket_capacity(m, b));
  check(fill && fill->shares == 21 && fill->price_mills == 10012 &&
            fill->fee_mills == 21,
        "market fill");
  m.limit_mills = 10011;
  check(!match(m, b, child, 21), "buy limit");
  m.side = Side::sell;
  check(!match(m, b, child, 21), "sell limit");
  m.limit_mills = 9998;
  check(match(m, b, child, 21)->price_mills == 9998, "sell marketable limit");
  b.quote_age_s = 31;
  check(bucket_capacity(m, b) == 0, "stale quote");
  ReplayClock clock;
  check(!clock.advance(0) && clock.advance(3), "jump");
  try {
    clock.advance(3);
  } catch (const std::invalid_argument &) {
    return 0;
  }
  return 1;
}
