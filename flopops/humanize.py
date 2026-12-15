"""Single source for bounded, randomized low-volume scheduling delays."""

from __future__ import annotations

import random
import time
from collections.abc import Callable

RandomInt = Callable[[int, int], int]


def jitter_seconds(minimum: int, maximum: int, *, randbelow: RandomInt | None = None) -> int:
    """Return a cryptographically randomized inclusive delay in seconds."""
    if not isinstance(minimum, int) or not isinstance(maximum, int):
        raise TypeError("jitter bounds must be integers")
    if minimum < 0 or maximum < minimum or maximum > 86_400:
        raise ValueError("jitter bounds must satisfy 0 <= minimum <= maximum <= 86400")
    draw = randbelow or random.SystemRandom().randint
    return draw(minimum, maximum)


def sleep_jitter(minimum: int, maximum: int, *, sleeper=time.sleep,
                 randbelow: RandomInt | None = None) -> int:
    """Sleep once for a bounded randomized delay and return the chosen seconds."""
    seconds = jitter_seconds(minimum, maximum, randbelow=randbelow)
    if seconds:
        sleeper(seconds)
    return seconds
