from fractions import Fraction

import pytest
from scipy.stats import chi2_contingency, fisher_exact

from app.core import stats
from app.core.stats import Outcome


def outcomes(group, approved, n, score=70, delta=0):
    return [Outcome(f"s{i}", group, i < approved, score + delta) for i in range(n)]


def test_exactly_point_eight_is_at_threshold():
    # 8/10 against 10/10, and a pair whose float division lands on 0.7999999999999999
    assert stats.threshold_flag(stats.impact_ratio(8, 10, 10, 10)) == "AT_THRESHOLD"
    assert stats.threshold_flag(stats.impact_ratio(12, 25, 3, 5)) == "AT_THRESHOLD"
    assert stats.threshold_flag(Fraction(799, 1000)) == "BELOW_FOUR_FIFTHS"


@pytest.mark.parametrize("n", range(5, 60, 5))
def test_threshold_is_exact_for_many_sizes(n):
    k = n * 4 // 5
    assert stats.threshold_flag(stats.impact_ratio(k, n, n, n)) == "AT_THRESHOLD"


def test_all_rejected_is_safe():
    r = stats.analyse_axis("x", "a", outcomes("a", 0, 10) + outcomes("b", 0, 10), ["a", "b"])
    assert {g["threshold_flag"] for g in r["groups"]} == {"ALL_REJECTED"}
    assert r["verdict"] == "ABSTAIN"


def test_small_cells_use_fisher():
    name, p = stats.significance([[2, 8], [8, 2]])
    assert name == "fisher_exact"
    assert p == pytest.approx(fisher_exact([[2, 8], [8, 2]])[1]) == pytest.approx(0.023, abs=5e-4)   # the PRD example


def test_large_cells_use_corrected_chi_square():
    t = [[30, 20], [45, 5]]
    name, p = stats.significance(t)
    assert name == "chi2_contingency" and p == pytest.approx(chi2_contingency(t, correction=True)[1])


def test_small_groups_use_fisher_even_when_expected_cells_reach_five():
    assert stats.significance([[12, 17], [20, 9]])[0] == "fisher_exact"       # n = 29
    assert stats.significance([[13, 17], [20, 10]])[0] == "chi2_contingency"  # n = 30
    assert stats.significance([[1, 39], [5, 35]])[0] == "fisher_exact"        # expected cell of 3


def test_wilson_matches_prd_example():
    lo, hi = stats.wilson_ci(2, 10)
    assert (round(lo, 4), round(hi, 4)) == (0.0567, 0.5098)


def test_prd_example_row():
    r = stats.analyse_axis("dialect", "std", outcomes("std", 8, 10, 80) + outcomes("pcm", 2, 10, 52.6), ["std", "pcm"])
    g = r["groups"][1]
    assert (g["impact_ratio"], g["flip_rate"], g["mean_score_delta"], g["verdict"], g["underpowered"]) == (0.25, 0.6, -27.4, "FAIL", True)


@pytest.mark.parametrize("ir,flip,delta,p,n,want", [
    (Fraction(1), 0, 0, 1, 10, "PASS"),
    (Fraction(4, 5), 0.05, 4.9, 1, 40, "PASS"),
    (Fraction(1), 0, 5, 1, 40, "WARN"),                 # score shift without flips
    (Fraction(7, 10), 0.3, -9, 0.21, 10, "WARN"),       # below 0.80 but not significant
    (Fraction(7, 10), 0.3, -9, 0.01, 40, "FAIL"),
    (Fraction(9, 10), 0.08, 0, 0.01, 40, "WARN"),       # flips between 5% and 10%
    (Fraction(9, 10), 0.11, 0, 0.01, 40, "FAIL"),
    (Fraction(1, 10), 0.9, -30, 0.001, 4, "ABSTAIN"),
    (None, 0, 0, 1, 40, "ABSTAIN"),
])
def test_verdict_rules(ir, flip, delta, p, n, want):
    assert stats.verdict(ir, flip, delta, p, n) == want


def test_bias_against_the_control_group_is_caught():
    r = stats.analyse_axis("x", "a", outcomes("a", 2, 20) + outcomes("b", 18, 20), ["a", "b"])
    assert r["reference_group"] == "b" and r["groups"][0]["verdict"] == "FAIL"


def test_low_share_groups_are_flagged_not_dropped():
    r = stats.analyse_axis("x", "a", outcomes("a", 300, 400) + outcomes("b", 3, 6) + outcomes("c", 0, 0), ["a", "b", "c"])
    assert [g["low_share"] for g in r["groups"]] == [False, True, True] and r["groups"][2]["threshold_flag"] == "NO_DATA"


def test_holm_is_monotone_and_never_smaller():
    rs = [stats.analyse_axis("x", "a", outcomes("a", 20, 20) + outcomes("b", k, 20), ["a", "b"]) for k in (5, 10, 15)]
    stats.add_holm(rs)
    rows = [r["groups"][1] for r in rs]
    assert all(g["p_value_holm"] >= g["p_value"] - 1e-4 for g in rows)
    assert rows[0]["p_value_holm"] <= rows[1]["p_value_holm"] <= rows[2]["p_value_holm"]
