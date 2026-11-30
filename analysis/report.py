"""Run the whole analysis and write the report.

    python -m analysis            ->  reports/campaign_report.md, reports/results.json, reports/figures/*.png

Steps: simulate the 8,000-customer dataset (campaign_data, scale 25) -> load it into SQLite -> run the
SQL in analysis/sql -> add statistics -> draw figures -> fill reports/report_template.md.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from campaign_data import CMP04_EXTRA_DINING, TRUE_RATES, generate, to_sqlite
from analysis import charts, metrics

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "reports"
FIGURES = REPORTS / "figures"
SCALE = 25


# ---------------------------------------------------------------- formatting
def pct(v, d=1):
    return f"{v * 100:.{d}f}%"


def pp(v, d=1):
    return f"{v * 100:+.{d}f} pp"


def ci_pp(lo, hi, d=1):
    return f"{lo * 100:+.{d}f} to {hi * 100:+.{d}f} pp"


def pval(p):
    return "< 0.001" if p < 0.001 else f"{p:.3f}"


def sgd(v, d=0):
    return "n/a" if v is None or (isinstance(v, float) and math.isnan(v)) else f"SGD {v:,.{d}f}"


def num(v, d=0):
    return f"{v:,.{d}f}"


def table(header, rows, align=None):
    align = align or ["---"] * len(header)
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(align) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def clean(o):
    """JSON-safe, rounded copy of a result structure (stable output for version control)."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if hasattr(o, "item"):
        o = o.item()
    if isinstance(o, float):
        return None if math.isnan(o) else round(o, 6)
    return o


# ---------------------------------------------------------------- analysis
def run() -> dict:
    tables = generate(scale=SCALE)
    con = to_sqlite(tables)
    small = metrics.campaign_summary(to_sqlite(generate(scale=1)))

    summary = metrics.campaign_summary(con)
    funnel = metrics.funnel(con)
    up = metrics.uplift(con, small_sizes=small)
    attr = metrics.attribution(con, up)
    by_age = metrics.segment_uplift(con, "CMP01", "age_band")
    by_seg = metrics.segment_uplift(con, "CMP01", "segment")
    mix = metrics.segment_mix(con, "CMP01")
    spend = metrics.card_spend(con)
    freq = metrics.contact_frequency(con)

    # Planted truth vs measured, for the validation section.
    conv = metrics.conversions(con)
    cmp01_test = conv[(conv.campaign_id == "CMP01") & (conv.group_flag == "test")]
    planted01 = sum(TRUE_RATES["CMP01"]["test"][b] * n for b, n in cmp01_test.age_band.value_counts().items()) / len(cmp01_test)
    truth = {cid: (planted01 if cid == "CMP01" else r["test"], r["control"]) for cid, r in TRUE_RATES.items()}

    FIGURES.mkdir(parents=True, exist_ok=True)
    u_rows = [(f"{r.campaign_id} {r.campaign_name}", r.uplift, r.ci_low, r.ci_high) for r in up.itertuples()]
    charts.uplift_ci(u_rows, FIGURES / "uplift_by_campaign.png", "Uplift in 30-day conversion: test minus control")
    charts.attribution_bars(attr, FIGURES / "attribution_vs_incremental.png")
    age_rows = [(f"Age {r.age_band}", r.uplift, r.ci_low, r.ci_high) for r in by_age.itertuples()]
    charts.uplift_ci(age_rows, FIGURES / "cmp01_uplift_by_age.png", "CMP01 Cashback Card Launch: uplift by age band")
    charts.spend_slope(spend["means"], FIGURES / "cmp04_card_spend.png")

    return dict(tables=tables, summary=summary, funnel=funnel, uplift=up, attribution=attr, by_age=by_age,
                by_segment=by_seg, mix=mix, spend=spend, frequency=freq, truth=truth)


# ---------------------------------------------------------------- report
def context(r: dict) -> dict:
    s, f, up, attr = r["summary"], r["funnel"], r["uplift"], r["attribution"]
    U = up.set_index("campaign_id")
    A = attr.set_index("campaign_id")
    ctx = {}
    for cid, row in U.iterrows():
        k = cid.lower()
        ctx |= {f"{k}_rt": pct(row.rate_test), f"{k}_rc": pct(row.rate_control), f"{k}_up": pp(row.uplift),
                f"{k}_ci": ci_pp(row.ci_low, row.ci_high), f"{k}_p": pval(row.p_value),
                f"{k}_inc": num(row.incremental), f"{k}_cpi": sgd(row.cost_per_incremental, 2),
                f"{k}_mde": pp(row.mde).lstrip("+"), f"{k}_power": pct(row.power_observed, 0),
                f"{k}_lt": num(A.at[cid, "last_touch"]), f"{k}_over": num(abs(A.at[cid, "over_credit"]))}

    ctx["n_customers"] = num(len(r["tables"]["customers"][1]))
    ctx["n_targets"] = num(len(r["tables"]["campaign_targets"][1]))
    ctx["n_events"] = num(len(r["tables"]["campaign_events"][1]))
    ctx["n_txns"] = num(len(r["tables"]["card_transactions"][1]))

    ctx["campaign_table"] = table(
        ["Campaign", "Product", "Objective", "Channel", "Launch", "Cost", "Test", "Control"],
        [[f"{x.campaign_id} {x.campaign_name}", x.product.replace("_", " "), x.objective, x.channel, x.launch_date,
          sgd(x.cost), num(x.test_size), num(x.control_size)] for x in s.itertuples()],
        ["---", "---", "---", "---", "---", "--:", "--:", "--:"])
    ctx["funnel_table"] = table(
        ["Campaign", "Channel", "Delivered", "Opened (of delivered)", "Clicked (of delivered)"],
        [[x.campaign_id, x.channel, pct(x.delivery_rate), "not tracked" if x.channel == "SMS" else pct(x.open_rate),
          pct(x.click_rate)] for x in f.itertuples()],
        ["---", "---", "--:", "--:", "--:"])
    ctx["uplift_table"] = table(
        ["Campaign", "Test rate", "Control rate", "Uplift", "95% CI", "p-value", "Incremental conversions"],
        [[f"{x.campaign_id} {x.campaign_name}", pct(x.rate_test), pct(x.rate_control), f"**{pp(x.uplift)}**",
          ci_pp(x.ci_low, x.ci_high), pval(x.p_value), f"{num(x.incremental)} ({num(x.incremental_low)} to {num(x.incremental_high)})"]
         for x in up.itertuples()],
        ["---", "--:", "--:", "--:", "--:", "--:", "--:"])
    ranked = up.sort_values("cost_per_incremental", na_position="last")
    ctx["cost_table"] = table(
        ["Campaign", "Channel", "Cost", "Incremental conversions", "Cost per incremental conversion"],
        [[f"{x.campaign_id} {x.campaign_name}", x.channel, sgd(x.cost), num(x.incremental),
          sgd(x.cost_per_incremental, 2) if x.incremental > 0 else "none: the campaign lowered conversion"]
         for x in ranked.itertuples()],
        ["---", "---", "--:", "--:", "--:"])
    ctx["attribution_table"] = table(
        ["Campaign", "Last-touch credit", "Incremental (95% CI)", "Last-touch minus incremental"],
        [[f"{x.campaign_id} {x.campaign_name}", num(x.last_touch),
          f"{num(x.incremental)} ({num(x.incremental_low)} to {num(x.incremental_high)})", f"{x.over_credit:+,.0f}"]
         for x in attr.itertuples()],
        ["---", "--:", "--:", "--:"])
    ctx["lt_total"] = num(attr.last_touch.sum())
    ctx["inc_total"] = num(attr.incremental.sum())
    ctx["organic"] = num(attr.attrs["organic"])

    ba = r["by_age"].set_index("age_band")
    ctx["age_table"] = table(
        ["Age band", "Test customers", "Test rate", "Control rate", "Uplift", "95% CI"],
        [[b, num(x.n_test), pct(x.rate_test), pct(x.rate_control), pp(x.uplift), ci_pp(x.ci_low, x.ci_high)]
         for b, x in ba.iterrows()],
        ["---", "--:", "--:", "--:", "--:", "--:"])
    ctx["age_young_up"], ctx["age_old_up"] = pp(ba.at["21-29", "uplift"]), pp(ba.at["50+", "uplift"])
    ctx["age_old_ci"] = ci_pp(ba.at["50+", "ci_low"], ba.at["50+", "ci_high"])
    bs, mix = r["by_segment"].set_index("segment"), r["mix"]
    ctx["segment_table"] = table(
        ["Segment", "Test customers", "Uplift", "95% CI", "Share of targets aged 21-29"],
        [[sg, num(x.n_test), pp(x.uplift), ci_pp(x.ci_low, x.ci_high), pct(mix.at[sg, "21-29"], 0)]
         for sg, x in bs.iterrows()],
        ["---", "--:", "--:", "--:", "--:"])
    ctx["mass_up"], ctx["affluent_up"] = pp(bs.at["Mass", "uplift"]), pp(bs.at["Affluent", "uplift"])
    ctx["mass_young"], ctx["affluent_young"] = pct(mix.at["Mass", "21-29"], 0), pct(mix.at["Affluent", "21-29"], 0)

    sp = r["spend"]
    d, dd, m = sp["did_total"], sp["did_dining"], sp["means"]
    cost04 = float(s.set_index("campaign_id").at["CMP04", "cost"])
    ctx |= {"did": sgd(d["diff"]), "did_ci": f"{sgd(d['ci_low'])} to {sgd(d['ci_high'])}",
            "did_dining": sgd(dd["diff"]), "did_dining_ci": f"{sgd(dd['ci_low'])} to {sgd(dd['ci_high'])}",
            "t_before": sgd(m["test"]["spend_before"]), "t_after": sgd(m["test"]["spend_after"]),
            "c_before": sgd(m["control"]["spend_before"]), "c_after": sgd(m["control"]["spend_after"]),
            "cmp04_n": num(d["n_test"]), "cmp04_total_lift": sgd(d["diff"] * d["n_test"]),
            "cmp04_per_sgd": f"{d['diff'] * d['n_test'] / cost04:.0f}", "zero_spend": pct(sp["zero_spend_share"], 0),
            "planted_dining": sgd(CMP04_EXTRA_DINING["mean_amount"])}

    fq = r["frequency"]
    ctx["freq_table"] = table(["Messages received in 2026", "Customers"],
                              [[k, num(v)] for k, v in fq["messages_distribution"].items()], ["--:", "--:"])
    ctx |= {"messaged": num(fq["customers_messaged"]), "share_3plus": pct(fq["share_3_plus"], 0),
            "share_14": pct(fq["share_repeat_within_14_days"], 0)}

    ctx["mde_table"] = table(
        ["Campaign", "Test / control size (8,000 customers)", "MDE", "Test / control size (320 customers)", "MDE",
         "Observed uplift"],
        [[x.campaign_id, f"{num(x.n_test)} / {num(x.n_control)}", pp(x.mde).lstrip("+"),
          f"{round(x.n_test / SCALE)} / {round(x.n_control / SCALE)}", pp(x.mde_small).lstrip("+"), pp(x.uplift)]
         for x in up.itertuples()],
        ["---", "--:", "--:", "--:", "--:", "--:"])
    ctx["mde_small_range"] = f"{up.mde_small.min() * 100:.0f} to {up.mde_small.max() * 100:.0f}"
    ctx["mde_range"] = f"{up.mde.min() * 100:.1f} to {up.mde.max() * 100:.1f}"

    tr = r["truth"]
    ctx["truth_table"] = table(
        ["Campaign", "Planted test rate", "Measured", "Planted control rate", "Measured", "Planted uplift inside 95% CI?"],
        [[cid, pct(tr[cid][0]), pct(U.at[cid, "rate_test"]), pct(tr[cid][1]), pct(U.at[cid, "rate_control"]),
          "yes" if U.at[cid, "ci_low"] <= tr[cid][0] - tr[cid][1] <= U.at[cid, "ci_high"] else "**no** (see note)"]
         for cid in U.index],
        ["---", "--:", "--:", "--:", "--:", "---"])
    return ctx


def results_json(r: dict) -> dict:
    return clean({
        "dataset": {"scale": SCALE, "rows": {k: len(v[1]) for k, v in r["tables"].items()}},
        "funnel": r["funnel"].to_dict(orient="records"),
        "uplift": r["uplift"].to_dict(orient="records"),
        "attribution": r["attribution"].to_dict(orient="records") + [{"campaign_id": "ORGANIC", "last_touch": r["attribution"].attrs["organic"]}],
        "cmp01_by_age_band": r["by_age"].to_dict(orient="records"),
        "cmp01_by_segment": r["by_segment"].to_dict(orient="records"),
        "cmp04_card_spend": r["spend"],
        "contact_frequency": r["frequency"],
    })


def main() -> None:
    r = run()
    template = (REPORTS / "report_template.md").read_text(encoding="utf-8")
    (REPORTS / "campaign_report.md").write_text(template.format_map(context(r)), encoding="utf-8")
    (REPORTS / "results.json").write_text(json.dumps(results_json(r), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote reports/campaign_report.md, reports/results.json and", len(list(FIGURES.glob("*.png"))), "figures")


if __name__ == "__main__":
    main()
