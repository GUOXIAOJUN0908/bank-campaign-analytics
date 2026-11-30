"""Small, dependency-free statistics for test-vs-control campaign measurement.

Everything here uses normal approximations, which are fine for the group sizes in this project
(hundreds to thousands per group). Formulas are standard and covered by tests/test_stats.py.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

Z_95 = 1.959963984540054      # two-sided 95%
Z_POWER_80 = 0.8416212335729143


def normal_cdf(z: float) -> float:
    return 0.5 * math.erfc(-z / math.sqrt(2))


def wilson_interval(x: int, n: int, z: float = Z_95) -> tuple[float, float]:
    """Wilson score interval for a single proportion x / n."""
    if n <= 0:
        raise ValueError("n must be positive")
    p = x / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return centre - half, centre + half


def newcombe_interval(x1: int, n1: int, x2: int, n2: int, z: float = Z_95) -> tuple[float, float]:
    """Newcombe hybrid score interval for p1 - p2 (Newcombe 1998, method 10).

    Unlike the simple Wald interval it behaves well when a rate is near 0, such as a control group
    in which nobody converts.
    """
    p1, p2 = x1 / n1, x2 / n2
    l1, u1 = wilson_interval(x1, n1, z)
    l2, u2 = wilson_interval(x2, n2, z)
    d = p1 - p2
    return d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)


@dataclass(frozen=True)
class UpliftResult:
    n_test: int
    conv_test: int
    n_control: int
    conv_control: int
    rate_test: float
    rate_control: float
    uplift: float            # rate_test - rate_control, in proportion points
    ci_low: float
    ci_high: float
    z: float
    p_value: float

    @property
    def significant(self) -> bool:
        return self.p_value < 0.05

    def as_dict(self) -> dict:
        return asdict(self) | {"significant": self.significant}


def uplift_test(conv_test: int, n_test: int, conv_control: int, n_control: int) -> UpliftResult:
    """Difference in conversion rate, test minus control.

    The 95% interval is Newcombe's. The p-value comes from the pooled two-proportion z-test
    (H0: both groups convert at the same rate).
    """
    p_t, p_c = conv_test / n_test, conv_control / n_control
    pooled = (conv_test + conv_control) / (n_test + n_control)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n_test + 1 / n_control))
    z = (p_t - p_c) / se if se > 0 else 0.0
    p_value = 2 * (1 - normal_cdf(abs(z)))
    low, high = newcombe_interval(conv_test, n_test, conv_control, n_control)
    return UpliftResult(n_test, conv_test, n_control, conv_control, p_t, p_c, p_t - p_c, low, high, z, p_value)


def minimum_detectable_effect(baseline: float, n_test: int, n_control: int,
                              z_alpha: float = Z_95, z_power: float = Z_POWER_80) -> float:
    """Smallest uplift (in proportion points) a test of this size detects with 80% power at 5% two-sided."""
    baseline = min(max(baseline, 1e-9), 1 - 1e-9)
    return (z_alpha + z_power) * math.sqrt(baseline * (1 - baseline) * (1 / n_test + 1 / n_control))


def power(effect: float, baseline: float, n_test: int, n_control: int, z_alpha: float = Z_95) -> float:
    """Chance that a two-sided 5% test of this size detects a true uplift of `effect` proportion points."""
    baseline = min(max(baseline, 1e-9), 1 - 1e-9)
    se = math.sqrt(baseline * (1 - baseline) * (1 / n_test + 1 / n_control))
    return normal_cdf(abs(effect) / se - z_alpha)


@dataclass(frozen=True)
class MeanDiffResult:
    n_test: int
    n_control: int
    mean_test: float
    mean_control: float
    diff: float
    ci_low: float
    ci_high: float
    p_value: float

    def as_dict(self) -> dict:
        return asdict(self)


def mean_difference(test: list[float], control: list[float]) -> MeanDiffResult:
    """Difference in means (test minus control) with a Welch standard error and a normal 95% interval."""
    def mean_var(xs):
        m = sum(xs) / len(xs)
        return m, sum((x - m) ** 2 for x in xs) / (len(xs) - 1)

    if len(test) < 2 or len(control) < 2:
        raise ValueError("each group needs at least two values")
    mt, vt = mean_var(test)
    mc, vc = mean_var(control)
    se = math.sqrt(vt / len(test) + vc / len(control))
    d = mt - mc
    p_value = 2 * (1 - normal_cdf(abs(d / se))) if se > 0 else 0.0
    return MeanDiffResult(len(test), len(control), mt, mc, d, d - Z_95 * se, d + Z_95 * se, p_value)
