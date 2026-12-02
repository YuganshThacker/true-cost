"""Example merchants: 26 weeks of daily settlements each (simulated, fictional).

Real use would load a merchant's own settlement history instead. Each profile
has a weekday pattern (weekend lift), day-to-day noise and occasional zero days
(holidays, outages). The D2C brand is also growing.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Profile:
    name: str
    mean_daily: float
    weekend_lift: float
    volatility: float
    growth: float = 0.0  # annual trend for the future, 0.4 = +40% a year


MERCHANTS = (
    Profile("Cloud kitchen", mean_daily=45_000, weekend_lift=0.45, volatility=0.25),
    Profile("Electronics store", mean_daily=110_000, weekend_lift=0.30, volatility=0.35),
    Profile("D2C brand", mean_daily=260_000, weekend_lift=0.10, volatility=0.30, growth=0.40),
)


def sales_history(p: Profile, weeks: int = 26, seed: int = 7) -> np.ndarray:
    """Daily settlements, Monday first, averaging about p.mean_daily."""
    rng = np.random.default_rng(seed)
    pattern = np.array([0.95, 0.95, 1.0, 1.0, 1.1, 1 + p.weekend_lift, 1 + 0.8 * p.weekend_lift])
    pattern = pattern / pattern.mean()
    noise = rng.lognormal(mean=-p.volatility**2 / 2, sigma=p.volatility, size=weeks * 7)
    closed = rng.random(weeks * 7) < 0.02
    days = np.tile(pattern, weeks) * noise * p.mean_daily
    days[closed] = 0.0
    return np.round(days)
