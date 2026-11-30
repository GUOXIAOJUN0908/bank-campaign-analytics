"""The statistics match published reference values and agree with each other."""
import math

import pytest

from analysis.stats import (mean_difference, minimum_detectable_effect, newcombe_interval, power,
                            uplift_test, wilson_interval)


def test_wilson_zero_successes():
    # 0 of 10: the Wilson 95% interval is 0 to 0.2775 (a Wald interval would collapse to 0 to 0).
    lo, hi = wilson_interval(0, 10)
    assert lo == pytest.approx(0, abs=1e-9) and hi == pytest.approx(0.2775, abs=5e-4)


def test_newcombe_reference_example():
    # Newcombe (1998), Statistics in Medicine 17:873-890, example (a): 56/70 vs 48/80, method 10.
    lo, hi = newcombe_interval(56, 70, 48, 80)
    assert lo == pytest.approx(0.0524, abs=5e-4) and hi == pytest.approx(0.3339, abs=5e-4)


def test_z_test_matches_pearson_chi_square():
    x1, n1, x2, n2 = 56, 70, 48, 80
    r = uplift_test(x1, n1, x2, n2)
    # Pearson chi-square (no continuity correction) on the 2x2 table equals z squared.
    table = [[x1, n1 - x1], [x2, n2 - x2]]
    total = n1 + n2
    cols = [x1 + x2, total - x1 - x2]
    chi2 = sum((table[i][j] - [n1, n2][i] * cols[j] / total) ** 2 / ([n1, n2][i] * cols[j] / total)
               for i in range(2) for j in range(2))
    assert r.z ** 2 == pytest.approx(chi2, rel=1e-9)
    assert r.p_value == pytest.approx(math.erfc(math.sqrt(chi2 / 2)), rel=1e-9)
    assert r.uplift == pytest.approx(0.2)


def test_zero_control_conversions_do_not_make_the_interval_overconfident():
    # 12/100 vs 0/25: the naive Wald interval treats the control rate as exactly 0 and excludes zero,
    # although the z-test is not significant. Newcombe's interval agrees with the test.
    r = uplift_test(12, 100, 0, 25)
    wald_low = r.uplift - 1.959964 * math.sqrt(0.12 * 0.88 / 100)
    assert wald_low > 0
    assert r.p_value > 0.05 and r.ci_low < 0 < r.uplift < r.ci_high < 1


def test_power_at_the_mde_is_80_percent():
    mde = minimum_detectable_effect(0.05, 2400, 600)
    assert power(mde, 0.05, 2400, 600) == pytest.approx(0.80, abs=1e-6)


def test_bigger_samples_detect_smaller_effects():
    assert minimum_detectable_effect(0.05, 3000, 750) < minimum_detectable_effect(0.05, 120, 30)


def test_mean_difference():
    r = mean_difference([1, 2, 3, 4], [1, 1, 1, 1])
    se = math.sqrt((5 / 3) / 4)
    assert r.diff == pytest.approx(1.5)
    assert (r.ci_low, r.ci_high) == pytest.approx((1.5 - 1.959964 * se, 1.5 + 1.959964 * se), abs=1e-6)
