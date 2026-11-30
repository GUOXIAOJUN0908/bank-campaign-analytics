"""Campaign metrics: run the SQL in analysis/sql, then add statistics in pandas."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from campaign_data import band
from analysis.stats import mean_difference, minimum_detectable_effect, power, uplift_test

SQL_DIR = Path(__file__).resolve().parent / "sql"
WINDOW_DAYS = 30


def query(con: sqlite3.Connection, name: str) -> pd.DataFrame:
    """Run analysis/sql/<name>.sql and return the result as a DataFrame."""
    return pd.read_sql_query((SQL_DIR / f"{name}.sql").read_text(encoding="utf-8"), con)


def campaign_summary(con) -> pd.DataFrame:
    return query(con, "01_campaign_summary")


def funnel(con) -> pd.DataFrame:
    f = query(con, "02_funnel")
    f["delivery_rate"] = f["delivered"] / f["test_size"]
    f["open_rate"] = f["opened"] / f["delivered"]          # NaN for SMS: no open tracking
    f["click_rate"] = f["clicked"] / f["delivered"]
    return f


def conversions(con) -> pd.DataFrame:
    c = query(con, "03_conversions")
    c["age_band"] = c["age"].map(band)
    return c


def _uplift_rows(conv: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    rows = []
    for key, g in conv.groupby(by, sort=True):
        t, c = g[g.group_flag == "test"], g[g.group_flag == "control"]
        if t.empty or c.empty:
            continue
        r = uplift_test(int(t.converted.sum()), len(t), int(c.converted.sum()), len(c))
        rows.append(dict(zip(by, key if isinstance(key, tuple) else (key,))) | r.as_dict())
    return pd.DataFrame(rows)


def uplift(con, small_sizes: pd.DataFrame | None = None) -> pd.DataFrame:
    """Test vs control conversion for every acquisition campaign, with incremental conversions,
    cost per incremental conversion and the minimum detectable effect (MDE).

    small_sizes: optional campaign summary of the 320-customer drills dataset, to show what the same
    analysis could detect at that size.
    """
    u = _uplift_rows(conversions(con), ["campaign_id"])
    s = campaign_summary(con).set_index("campaign_id")
    u = u.join(s[["campaign_name", "channel", "product", "cost"]], on="campaign_id")
    u["relative_lift"] = u["uplift"] / u["rate_control"].where(u["rate_control"] > 0)
    u["incremental"] = u["uplift"] * u["n_test"]
    u["incremental_low"] = u["ci_low"] * u["n_test"]
    u["incremental_high"] = u["ci_high"] * u["n_test"]
    u["cost_per_incremental"] = (u["cost"] / u["incremental"]).where(u["incremental"] > 0)
    u["mde"] = [minimum_detectable_effect(r.rate_control, r.n_test, r.n_control) for r in u.itertuples()]
    u["power_observed"] = [power(r.uplift, r.rate_control, r.n_test, r.n_control) for r in u.itertuples()]
    if small_sizes is not None:
        small = small_sizes.set_index("campaign_id")
        u["mde_small"] = [minimum_detectable_effect(r.rate_control, int(small.at[r.campaign_id, "test_size"]),
                                                    int(small.at[r.campaign_id, "control_size"]))
                          for r in u.itertuples()]
    return u


def segment_uplift(con, campaign_id: str, by: str) -> pd.DataFrame:
    """Uplift of one campaign broken down by age_band or segment."""
    conv = conversions(con)
    return _uplift_rows(conv[conv.campaign_id == campaign_id], [by])


def segment_mix(con, campaign_id: str) -> pd.DataFrame:
    """Share of each segment's targeted customers in each age band (explains segment differences)."""
    conv = conversions(con)
    g = conv[conv.campaign_id == campaign_id]
    return pd.crosstab(g["segment"], g["age_band"], normalize="index")


def attribution(con, uplift_table: pd.DataFrame) -> pd.DataFrame:
    """Last-touch credited customers next to the incremental conversions measured with control groups."""
    lt = query(con, "04_last_touch").rename(columns={"credited_to": "campaign_id", "customers": "last_touch"})
    a = uplift_table[["campaign_id", "campaign_name", "conv_test", "incremental",
                      "incremental_low", "incremental_high"]].merge(
        lt[["campaign_id", "last_touch"]], on="campaign_id", how="left")
    a["last_touch"] = a["last_touch"].fillna(0).astype(int)
    a["over_credit"] = a["last_touch"] - a["incremental"]
    organic = int(lt.loc[lt.campaign_id == "ORGANIC", "last_touch"].sum())
    a.attrs["organic"] = organic
    return a


def contact_frequency(con) -> dict:
    f = query(con, "05_contact_frequency")
    dist = f["messages"].value_counts().sort_index()
    return {
        "customers_messaged": int(len(f)),
        "messages_distribution": {int(k): int(v) for k, v in dist.items()},
        "share_3_plus": float((f["messages"] >= 3).mean()),
        "repeat_within_14_days": int((f["min_gap_days"] < 14).sum()),
        "share_repeat_within_14_days": float((f["min_gap_days"] < 14).mean()),
    }


def card_spend(con) -> dict:
    """CMP04 difference-in-differences: change in 30-day spend, test minus control."""
    s = query(con, "06_card_spend")
    s["change"] = s["spend_after"] - s["spend_before"]
    s["dining_change"] = s["dining_after"] - s["dining_before"]
    t, c = s[s.group_flag == "test"], s[s.group_flag == "control"]
    total = mean_difference(t["change"].tolist(), c["change"].tolist())
    dining = mean_difference(t["dining_change"].tolist(), c["dining_change"].tolist())
    means = s.groupby("group_flag")[["spend_before", "spend_after", "dining_before", "dining_after"]].mean()
    return {"did_total": total.as_dict(), "did_dining": dining.as_dict(),
            "means": {g: {k: float(v) for k, v in row.items()} for g, row in means.iterrows()},
            "zero_spend_share": float(((s.spend_before == 0) & (s.spend_after == 0)).mean())}
