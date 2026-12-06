#pragma once

#include <cstdint>

// Blink red for five seconds, then show green for two seconds.
class DetectionSequence {
 public:
  void start(uint32_t now) {
    started_ = now;
    active_ = true;
  }

  bool active() const { return active_; }

  bool red(uint32_t now) const { return active_ && elapsed(now) < 5000 && (elapsed(now) / 250) % 2 == 0; }
  bool green(uint32_t now) const { return active_ && elapsed(now) >= 5000 && elapsed(now) < 7000; }

  bool beep(uint32_t now) const {
    if (!active_) return false;
    const uint32_t ms = elapsed(now);
    return ms < 200 || (ms >= 5000 && ms < 5200) || (ms >= 5400 && ms < 5600);
  }

  bool finishIfDue(uint32_t now) {
    if (!active_ || elapsed(now) < 7000) return false;
    active_ = false;
    return true;
  }

 private:
  uint32_t elapsed(uint32_t now) const { return now - started_; }
  uint32_t started_ = 0;
  bool active_ = false;
};
