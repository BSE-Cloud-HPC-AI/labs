"""The watchdog: stop a run before it freezes the machine.

Three rules, checked about ten times a second while the command runs:

* memory floor: available memory falls below a floor (a fraction of RAM, or an absolute minimum, whichever is
  larger, but never more than FLOOR_CAP_FRACTION of RAM so that small machines and small containers can run);
* swap growth: swap in use has grown by more than a bound since the run started;
* time cap: the run has lasted longer than a number of seconds.

The decision is a pure function of numbers (class Judge), so it is tested with synthetic samples. Sampling,
and stopping the process tree, live in runner.py.

Memory and swap rules need CONSECUTIVE samples over the line (default 3, about 0.3 s) so one noisy sample does
not kill a healthy run. A sample far under the line (below half the floor) stops at once.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

GIB = 2**30
MIB = 2**20

DEFAULT_FLOOR = "15%/1GiB"        # the larger of 15 percent of RAM and 1 GiB
DEFAULT_SWAP_LIMIT = "1GiB"       # swap may grow by this much over the start
DEFAULT_TIME_LIMIT = 300.0        # seconds
FLOOR_CAP_FRACTION = 0.40         # the floor never exceeds 40 percent of RAM
CONSECUTIVE = 3
SAMPLE_INTERVAL = 0.05

REASONS = ("memory-floor", "swap-growth", "time-limit")


class SpecError(ValueError):
    """A bad --mem-floor / --swap-limit / --time-limit value, phrased for a human."""


_UNITS = {"b": 1, "k": 1024, "kb": 1024, "kib": 1024, "m": MIB, "mb": MIB, "mib": MIB,
          "g": GIB, "gb": GIB, "gib": GIB, "t": 2**40, "tb": 2**40, "tib": 2**40}


def parse_bytes_or_percent(text: str) -> tuple[str, float]:
    """'15%' -> ('pct', 0.15); '1.5GiB' -> ('bytes', 1610612736.0). Binary units (GB means GiB, like the lab)."""
    t = text.strip().lower().replace(" ", "")
    m = re.fullmatch(r"([0-9]*\.?[0-9]+)(%|[a-z]*)", t)
    if not m:
        raise SpecError(f"I do not understand '{text}'. Use a percentage like 15% or a size like 1GiB or 512MiB.")
    num, unit = float(m.group(1)), m.group(2)
    if unit == "%":
        if not 0 < num < 100:
            raise SpecError(f"'{text}' is not a sensible percentage. Use something between 1% and 90%.")
        return "pct", num / 100
    if unit == "":
        raise SpecError(f"'{text}' has no unit. Write 1GiB or 512MiB, or a percentage like 15%.")
    if unit not in _UNITS:
        raise SpecError(f"I do not know the unit '{unit}' in '{text}'. Use MiB or GiB.")
    return "bytes", num * _UNITS[unit]


@dataclass(frozen=True)
class Limits:
    """What the watchdog enforces. Fractions and bytes are resolved against RAM by floor_bytes()."""
    floor_fraction: float | None = 0.15
    floor_min_bytes: int | None = GIB
    swap_fraction: float | None = None
    swap_bytes: int | None = GIB
    time_limit: float | None = DEFAULT_TIME_LIMIT
    consecutive: int = CONSECUTIVE

    def floor_bytes(self, total: int) -> int | None:
        """Floor for a machine with `total` bytes of usable RAM, or None if the rule is off."""
        if self.floor_fraction is None and self.floor_min_bytes is None:
            return None
        parts = []
        if self.floor_fraction is not None:
            parts.append(self.floor_fraction * total)
        if self.floor_min_bytes is not None:
            parts.append(self.floor_min_bytes)
        return int(min(max(parts), FLOOR_CAP_FRACTION * total))

    def swap_bound(self, total: int) -> int | None:
        parts = []
        if self.swap_fraction is not None:
            parts.append(self.swap_fraction * total)
        if self.swap_bytes is not None:
            parts.append(self.swap_bytes)
        return int(min(parts)) if parts else None


def parse_limits(mem_floor: str | None = None, swap_limit: str | None = None, time_limit: str | None = None) -> Limits:
    """Build Limits from the command-line strings. None means "the default"; 'off' switches a rule off."""
    kw: dict = {}
    spec = DEFAULT_FLOOR if mem_floor is None else mem_floor
    if spec.strip().lower() == "off":
        kw.update(floor_fraction=None, floor_min_bytes=None)
    else:
        frac = absb = None
        for part in spec.split("/"):
            kind, val = parse_bytes_or_percent(part)
            if kind == "pct":
                frac = val
            else:
                absb = int(val)
        kw.update(floor_fraction=frac, floor_min_bytes=absb)
    spec = DEFAULT_SWAP_LIMIT if swap_limit is None else swap_limit
    if spec.strip().lower() == "off":
        kw.update(swap_fraction=None, swap_bytes=None)
    else:
        frac = absb = None
        for part in spec.split("/"):
            kind, val = parse_bytes_or_percent(part)
            if kind == "pct":
                frac = val
            else:
                absb = int(val)
        kw.update(swap_fraction=frac, swap_bytes=absb)
    if time_limit is None:
        kw.update(time_limit=DEFAULT_TIME_LIMIT)
    elif time_limit.strip().lower() == "off":
        kw.update(time_limit=None)
    else:
        try:
            secs = float(time_limit)
        except ValueError:
            raise SpecError(f"'{time_limit}' is not a number of seconds. Write for example 240.") from None
        if secs <= 0:
            raise SpecError("The time limit must be more than 0 seconds. Use 'off' for no limit.")
        kw.update(time_limit=secs)
    return Limits(**kw)


@dataclass
class Stop:
    reason: str
    detail: str
    at_seconds: float


class Judge:
    """Feed it samples; it says when to stop and remembers the extremes it saw."""

    def __init__(self, limits: Limits, total: int, swap_start: int, available_start: int | None = None):
        self.limits = limits
        self.total = total
        self.swap_start = swap_start
        self.floor = limits.floor_bytes(total)
        self.swap_bound = limits.swap_bound(total)
        self.available_start = available_start
        self.min_available = available_start if available_start is not None else total
        self.max_swap_growth = 0
        self._low = 0
        self._swap_high = 0
        self.stop: Stop | None = None

    def feed(self, elapsed: float, available: int, swap_used: int) -> Stop | None:
        """One sample. Returns a Stop the first time a rule trips, and the same Stop afterwards."""
        if self.stop:
            return self.stop
        self.min_available = min(self.min_available, available)
        growth = max(0, swap_used - self.swap_start)
        self.max_swap_growth = max(self.max_swap_growth, growth)
        lim = self.limits

        if lim.time_limit is not None and elapsed >= lim.time_limit:
            self.stop = Stop("time-limit", f"the run lasted {elapsed:.0f} s, the cap is {lim.time_limit:.0f} s", elapsed)
            return self.stop

        if self.floor is not None:
            if available < self.floor:
                self._low += 1
            else:
                self._low = 0
            if available < self.floor // 2 or self._low >= lim.consecutive:
                self.stop = Stop("memory-floor",
                                 f"available memory fell to {available / GIB:.2f} GiB, below the floor of {self.floor / GIB:.2f} GiB",
                                 elapsed)
                return self.stop

        if self.swap_bound is not None:
            if growth > self.swap_bound:
                self._swap_high += 1
            else:
                self._swap_high = 0
            if self._swap_high >= lim.consecutive:
                self.stop = Stop("swap-growth",
                                 f"swap in use grew by {growth / GIB:.2f} GiB, past the bound of {self.swap_bound / GIB:.2f} GiB",
                                 elapsed)
                return self.stop
        return None

    def summary(self) -> dict:
        return {
            "min_available_bytes": self.min_available,
            "max_swap_growth_bytes": self.max_swap_growth,
        }
