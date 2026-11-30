"""The analysis recovers the planted effects, and the SQL agrees with an independent pandas calculation."""
import datetime as dt

import pandas as pd
import pytest

from analysis import metrics
from campaign_data import TRUE_RATES


@pytest.fixture(scope="module")
def uplift(con):
    return metrics.uplift(con).set_index("campaign_id")


@pytest.mark.parametrize("cid", ["CMP02", "CMP03", "CMP05"])
def test_measured_rates_equal_planted_rates(uplift, cid):
    assert uplift.at[cid, "rate_test"] == pytest.approx(TRUE_RATES[cid]["test"], abs=0.005)
    assert uplift.at[cid, "rate_control"] == pytest.approx(TRUE_RATES[cid]["control"], abs=0.005)


def test_planted_uplift_inside_every_interval(uplift, con):
    conv = metrics.conversions(con)
    t01 = conv[(conv.campaign_id == "CMP01") & (conv.group_flag == "test")]
    planted01 = t01.age_band.map(TRUE_RATES["CMP01"]["test"]).mean() - TRUE_RATES["CMP01"]["control"]
    for cid, row in uplift.iterrows():
        planted = planted01 if cid == "CMP01" else TRUE_RATES[cid]["test"] - TRUE_RATES[cid]["control"]
        assert row.ci_low <= planted <= row.ci_high, cid


def test_harmful_campaign_is_detected(uplift):
    assert uplift.at["CMP05", "ci_high"] < 0 and uplift.at["CMP05", "significant"]


def test_younger_customers_respond_more_to_cmp01(con):
    by_age = metrics.segment_uplift(con, "CMP01", "age_band").set_index("age_band")["uplift"]
    assert list(by_age.sort_values(ascending=False).index) == ["21-29", "30-39", "40-49", "50+"]


def test_last_touch_over_credits_overall(con, uplift):
    a = metrics.attribution(con, uplift.reset_index())
    assert a.last_touch.sum() > a.incremental.sum()
    cmp05 = a.set_index("campaign_id").loc["CMP05"]
    assert cmp05.last_touch > 0 > cmp05.incremental


def test_dining_campaign_lift_is_all_dining(con):
    s = metrics.card_spend(con)
    assert s["did_total"]["ci_low"] > 0
    assert abs(s["did_total"]["diff"] - s["did_dining"]["diff"]) < 20


def test_sql_conversions_match_pandas(tables, con):
    """Recompute CMP03 conversions in pandas, straight from the generated rows, and compare with the SQL."""
    t = pd.DataFrame(tables["campaign_targets"][1], columns=tables["campaign_targets"][0])
    a = pd.DataFrame(tables["applications"][1], columns=tables["applications"][0])
    t = t[t.campaign_id == "CMP03"].copy()
    a = a[(a["product"] == "insurance") & (a.status == "approved")]
    m = t.merge(a, on="customer_id", how="left")
    cd = pd.to_datetime(m.contact_date)
    ad = pd.to_datetime(m.apply_date)
    m["hit"] = (ad >= cd) & (ad <= cd + dt.timedelta(days=30))
    expected = m.groupby(["group_flag", "customer_id"]).hit.any().groupby("group_flag").sum()
    sql = metrics.conversions(con)
    got = sql[sql.campaign_id == "CMP03"].groupby("group_flag").converted.sum()
    assert got.to_dict() == {k: int(v) for k, v in expected.items()}
