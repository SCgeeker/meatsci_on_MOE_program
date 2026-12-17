"""保留樣本計分的測試（虛構資料，期望值為手算）。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import holdout_score as hs  # noqa: E402


def row(no, stratum, human, weight, named="不適用", page="3"):
    return ({"no": str(no), "pdf": "", "has_inferential": human, "test_named": named, "evidence_page": page, "note": ""},
            {"no": str(no), "stratum": stratum, "weight": str(weight)})


def data(*specs):
    pairs = [row(i, *s) for i, s in enumerate(specs, 1)]
    return hs.merge([p[0] for p in pairs], [p[1] for p in pairs])


SPEC = [("inferential", "有", 2, "寫明"), ("inferential", "有", 2, "寫明"), ("inferential", "沒有", 4),
        ("other", "有", 3, "只說顯著"), ("other", "沒有", 5), ("other", "沒有", 4), ("other", "無法判斷", 10)]


def test_weighted_rates_by_hand():
    r = hs.estimate(data(*SPEC), "exclude")
    assert r["sensitivity"] == pytest.approx(4 / 7)
    assert r["specificity"] == pytest.approx(9 / 13)
    assert r["prevalence_human"] == pytest.approx(7 / 20)
    assert r["prevalence_program"] == pytest.approx(8 / 20)


def test_undecided_scenarios_move_in_the_right_direction():
    d = data(*SPEC)
    assert hs.estimate(d, "yes")["sensitivity"] == pytest.approx(4 / 17)
    assert hs.estimate(d, "no")["specificity"] == pytest.approx(19 / 23)


def test_stratum_errors_count_the_wrong_side_of_each_stratum():
    e = hs.stratum_errors(data(*SPEC), "exclude")
    assert e["other"][:2] == (1, 3) and e["inferential"][:2] == (1, 3)


def test_wilson_known_value_and_zero():
    assert hs.wilson(5, 10) == pytest.approx((0.2366, 0.7634), abs=1e-4)
    lo, hi = hs.wilson(0, 20)
    assert lo == pytest.approx(0, abs=1e-12) and hi == pytest.approx(0.1611, abs=1e-4)


def test_merge_matches_by_number_not_by_order():
    s, k = zip(*[row(1, "other", "沒有", 5), row(2, "inferential", "有", 2, "寫明")])
    assert {r["no"]: (r["stratum"], r["human"]) for r in hs.merge(list(s), list(k)[::-1])} == {
        "1": ("other", "沒有"), "2": ("inferential", "有")}


@pytest.mark.parametrize("bad", [("other", "", 1), ("other", "有", 1, "不適用"), ("other", "有", 1, "寫明", "")])
def test_incomplete_sheet_is_refused(bad):
    with pytest.raises(SystemExit, match="未填完"):
        data(bad)


def test_numbers_must_agree():
    s, _ = row(1, "other", "沒有", 1)
    _, k = row(2, "other", "沒有", 1)
    with pytest.raises(SystemExit, match="編號"):
        hs.merge([s], [k])


def test_bootstrap_is_reproducible_and_brackets_estimate():
    d = data(*SPEC * 5)
    a, b = hs.bootstrap(d, "exclude", 500, 1), hs.bootstrap(d, "exclude", 500, 1)
    assert a == b
    for k, v in hs.estimate(d, "exclude").items():
        assert a[k][0] <= v <= a[k][1]
