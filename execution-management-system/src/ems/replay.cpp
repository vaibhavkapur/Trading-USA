#include "ems/replay.hpp"
#include <algorithm>
#include <numeric>
#include <utility>

namespace ems {
namespace {
std::ostream &event(std::ostream &out, std::string_view type, Int slot) {
  return out << "{\"schema_version\":1,\"event\":\"" << type
             << "\",\"slot\":" << slot;
}
void validate(const MarketVolumeBucket &b, Int horizon) {
  if (b.slot < 0 || b.slot > horizon || b.bid_mills < 1 ||
      b.ask_mills < b.bid_mills || b.ask_mills > 1000000000 ||
      b.traded_mills < 0 || b.traded_mills > 1000000000 || b.volume < 0 ||
      b.volume > 1000000000 || (b.volume > 0) != (b.traded_mills > 0) ||
      ((b.halted || b.slot == 0) && b.volume) || b.quote_age_s < 0 ||
      b.quote_age_s > 1000000000)
    throw std::invalid_argument(
        "invalid bucket clock, quote, tape price or volume");
}
} // namespace
Replay::Replay(ExecutionMandate config, Int end, std::ostream &output)
    : mandate(std::move(config)), scheduler(mandate), out(output),
      horizon(end) {
  if (end < 1 || end > mandate.slots || mandate.ttl_slots < 1 ||
      mandate.ttl_slots > 10000 || mandate.max_quote_age_s < 0 ||
      mandate.max_quote_age_s > 86400 || mandate.impact_mills < 0 ||
      mandate.impact_mills > 1000000 || mandate.fee_mills < 0 ||
      mandate.fee_mills > 1000000 ||
      (mandate.limit_mills &&
       (*mandate.limit_mills < 1 || *mandate.limit_mills > 1000000000)))
    throw std::invalid_argument(
        "invalid replay horizon, expiry, costs or limit");
}
void Replay::cancel(const ChildOrder &child, Int slot,
                    std::string_view reason) {
  progress.pending -= child.remaining;
  event(out, "cancel_ack", slot)
      << ",\"child_id\":" << child.id << ",\"shares\":" << child.remaining
      << ",\"reason\":\"" << reason << "\"}\n";
}
void Replay::cancel_all(Int slot, std::string_view reason) {
  for (const auto &child : children)
    cancel(child, slot, reason);
  children.clear();
}
void Replay::match_children(const MarketVolumeBucket &b) {
  Int capacity = bucket_capacity(mandate, b);
  for (auto &child : children) {
    if (capacity > 0) {
      if (auto fill = match(mandate, b, child, capacity)) {
        capacity -= fill->shares;
        child.remaining -= fill->shares;
        progress.pending -= fill->shares;
        progress.filled += fill->shares;
        event(out, "fill", b.slot)
            << ",\"child_id\":" << fill->child_id
            << ",\"shares\":" << fill->shares
            << ",\"price_mills\":" << fill->price_mills
            << ",\"fee_mills\":" << fill->fee_mills << "}\n";
      }
    }
    if (child.remaining && child.cancel_pending) {
      cancel(child, b.slot, "ttl");
      child.remaining = 0;
    } else if (child.remaining && b.slot < horizon &&
               cancel_due(child, b.slot, mandate.ttl_slots)) {
      child.cancel_pending = true;
      event(out, "cancel_request", b.slot)
          << ",\"child_id\":" << child.id << "}\n";
    }
  }
  std::erase_if(children,
                [](const auto &child) { return child.remaining == 0; });
}
void Replay::submit(Int slot, Int qty) {
  children.push_back({next_id++, slot, qty, false});
  progress.pending += qty;
  event(out, "submit", slot) << ",\"child_id\":" << children.back().id
                             << ",\"shares\":" << qty << "}\n";
}
void Replay::step(const MarketVolumeBucket &b) {
  validate(b, horizon);
  const bool gap = clock.advance(b.slot);
  if (gap)
    event(out, "clock_gap", b.slot) << "}\n";
  killed |= b.kill;
  const std::string_view hold = killed     ? "kill"
                                : b.halted ? "halt"
                                : b.quote_age_s > mandate.max_quote_age_s
                                    ? "stale"
                                    : "";
  if (!hold.empty() || gap)
    cancel_all(b.slot, hold.empty() ? "clock_gap" : hold);
  else
    match_children(b);

  // A clock jump may skip multiple timed targets. POV can only use reported
  // tape.
  const Int due = gap && mandate.strategy != Strategy::pov
                      ? scheduler.next(b.slot - 1, observed_volume).target
                      : previous_target;
  observed_volume += b.volume;
  std::string_view status = "working";
  if (b.slot == horizon) {
    cancel_all(b.slot, "end");
    status = horizon == mandate.slots ? "deadline" : "session_close";
  } else {
    const auto slice = scheduler.next(b.slot, observed_volume);
    previous_target = slice.target;
    const Int qty = release_quantity(slice, progress);
    if (qty && hold.empty())
      submit(b.slot, qty);
  }
  if (!hold.empty() && b.slot != horizon)
    status = hold;
  if (killed)
    status = "killed";
  if (progress.filled == mandate.shares)
    status = "filled";
  const Int reserved = std::accumulate(
      children.begin(), children.end(), Int{0},
      [](Int sum, const ChildOrder &child) { return sum + child.remaining; });
  if (progress.pending != reserved ||
      progress.filled + reserved > mandate.shares)
    throw std::logic_error("parent conservation failed");
  event(out, "progress", b.slot)
      << ",\"filled\":" << progress.filled << ",\"pending\":" << reserved
      << ",\"available\":" << mandate.shares - progress.filled - reserved
      << ",\"due\":" << due
      << ",\"behind\":" << std::max<Int>(0, due - progress.filled)
      << ",\"next_target\":" << previous_target << ",\"status\":\"" << status
      << "\"}\n";
}
} // namespace ems
