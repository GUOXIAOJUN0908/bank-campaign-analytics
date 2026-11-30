"""The simulated data is reproducible and internally consistent."""
import json
from pathlib import Path

import pytest

from campaign_data import TRUE_RATES, generate

ROOT = Path(__file__).resolve().parent.parent


def test_scale_1_is_exactly_the_drills_dataset():
    committed = json.loads((ROOT / "drills" / "data.json").read_text(encoding="utf-8"))
    for name, (cols, rows) in generate(scale=1).items():
        assert committed[name]["columns"] == cols
        assert committed[name]["rows"] == [list(r) for r in rows], name


def test_same_seed_same_data():
    assert generate(scale=2) == generate(scale=2)


def test_scale_limits():
    with pytest.raises(ValueError):
        generate(scale=31)


def test_audiences_scale(tables):
    assert len(tables["customers"][1]) == 8000


def test_targets_are_unique_and_groups_are_valid(tables):
    targets = tables["campaign_targets"][1]
    keys = [(c, cid) for c, cid, _, _ in targets]
    assert len(keys) == len(set(keys))
    assert {g for _, _, g, _ in targets} == {"test", "control"}


def test_control_customers_receive_no_messages(tables):
    test = {(c, cid) for c, cid, g, _ in tables["campaign_targets"][1] if g == "test"}
    assert all((c, cid) in test for c, cid, _, _ in tables["campaign_events"][1])


def test_control_share_is_20_percent(tables):
    from collections import Counter
    by = Counter((c, g) for c, _, g, _ in tables["campaign_targets"][1])
    for camp in {c for c, _ in by}:
        share = by[(camp, "control")] / (by[(camp, "control")] + by[(camp, "test")])
        assert share == pytest.approx(0.2, abs=0.002), camp


def test_reminder_goes_only_to_the_launch_test_group(tables):
    targets = tables["campaign_targets"][1]
    cmp01_test = {cid for c, cid, g, _ in targets if c == "CMP01" and g == "test"}
    assert {cid for c, cid, _, _ in targets if c == "CMP06"} <= cmp01_test


def test_true_rates_cover_every_acquisition_campaign(tables):
    acquisition = {c[0] for c in tables["campaigns"][1] if c[3] == "acquisition"}
    assert acquisition == set(TRUE_RATES)
