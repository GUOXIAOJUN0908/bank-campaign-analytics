"""Simulated retail-bank campaign data: customers, six 2026 campaigns with test/control groups,
email/SMS/app events, product applications and card spend.

    from campaign_data import generate
    tables = generate(scale=1)    # 320 customers  - the SQL drills dataset
    tables = generate(scale=25)   # 8,000 customers - the analysis dataset

Everything is fictional. The effects are planted on purpose (TRUE_RATES, CMP04_EXTRA_DINING), so the
analysis can be checked against a known truth. The same seed and scale always give the same data.
"""
from __future__ import annotations

import datetime as dt
import math
import random
import sqlite3

SEED = 20261127
D, TD = dt.date, dt.timedelta

# Planted truth: share of each group that converts (approved application for the campaign's product)
# within 30 days of the contact date. CMP01's test rate depends on the customer's age band.
TRUE_RATES = {
    "CMP01": {"test": {"21-29": 0.24, "30-39": 0.15, "40-49": 0.08, "50+": 0.06}, "control": 0.035},
    "CMP02": {"test": 0.16, "control": 0.06},
    "CMP03": {"test": 0.10, "control": 0.05},
    "CMP05": {"test": 0.035, "control": 0.06},
    "CMP06": {"test": 0.12, "control": 0.0},
}
# CMP04 (usage campaign): from launch, test-group cardholders make extra Dining transactions on top of
# their usual spend, at 45% of their usual daily transaction rate, averaging about SGD 53 each.
CMP04_EXTRA_DINING = {"rate_vs_usual": 0.45, "mean_amount": round(48 * math.exp(0.45 ** 2 / 2), 1)}

SCHEMA = """CREATE TABLE customers (customer_id TEXT PRIMARY KEY, age INTEGER, segment TEXT, join_date TEXT, marketing_consent INTEGER);
CREATE TABLE campaigns (campaign_id TEXT PRIMARY KEY, campaign_name TEXT, product TEXT, objective TEXT, channel TEXT, launch_date TEXT, cost REAL);
CREATE TABLE campaign_targets (campaign_id TEXT, customer_id TEXT, group_flag TEXT, contact_date TEXT);
CREATE TABLE campaign_events (campaign_id TEXT, customer_id TEXT, event_type TEXT, event_time TEXT);
CREATE TABLE applications (app_id INTEGER PRIMARY KEY, customer_id TEXT, product TEXT, apply_date TEXT, status TEXT);
CREATE TABLE card_transactions (txn_id INTEGER PRIMARY KEY, customer_id TEXT, txn_date TEXT, amount REAL, category TEXT);"""

COLUMNS = {
    "customers": ["customer_id", "age", "segment", "join_date", "marketing_consent"],
    "campaigns": ["campaign_id", "campaign_name", "product", "objective", "channel", "launch_date", "cost"],
    "campaign_targets": ["campaign_id", "customer_id", "group_flag", "contact_date"],
    "campaign_events": ["campaign_id", "customer_id", "event_type", "event_time"],
    "applications": ["app_id", "customer_id", "product", "apply_date", "status"],
    "card_transactions": ["txn_id", "customer_id", "txn_date", "amount", "category"],
}

# Column documentation (shown on the drills page).
DOCS = [
    ("customers", "客户主表，每位客户一行。", [
        ("customer_id", "TEXT", "客户编号"),
        ("age", "INTEGER", "年龄"),
        ("segment", "TEXT", "客户分层：`Mass` / `Affluent` / `Premier`"),
        ("join_date", "TEXT", "开户日期"),
        ("marketing_consent", "INTEGER", "`1` = 同意接收营销信息"),
    ]),
    ("campaigns", "2026 年的 6 个营销活动。", [
        ("campaign_id", "TEXT", "活动编号"),
        ("campaign_name", "TEXT", "活动名称"),
        ("product", "TEXT", "推广的产品：`credit_card` / `fixed_deposit` / `insurance` / `personal_loan`"),
        ("objective", "TEXT", "`acquisition` = 获客（开新产品），`usage` = 促进现有客户使用"),
        ("channel", "TEXT", "`Email` / `SMS` / `App push`"),
        ("launch_date", "TEXT", "上线日期"),
        ("cost", "REAL", "活动成本（SGD）"),
    ]),
    ("campaign_targets", "每个活动选中的客户，每人每个活动一行。", [
        ("campaign_id", "TEXT", "活动编号"),
        ("customer_id", "TEXT", "客户编号"),
        ("group_flag", "TEXT", "`test` = 实验组（被触达），`control` = 对照组（不触达）"),
        ("contact_date", "TEXT", "触达日期。对照组没有真正发送，这是用来对比的参考日期"),
    ]),
    ("campaign_events", "实验组的触达事件。同一人可能有多条 `opened`；短信无法追踪打开，只有 `delivered` 和 `clicked`。", [
        ("campaign_id", "TEXT", "活动编号"),
        ("customer_id", "TEXT", "客户编号"),
        ("event_type", "TEXT", "`delivered` / `opened` / `clicked`"),
        ("event_time", "TEXT", "`YYYY-MM-DD HH:MM:SS`"),
    ]),
    ("applications", "2025–2026 年的产品申请，包括被拒的申请。", [
        ("app_id", "INTEGER", "申请编号"),
        ("customer_id", "TEXT", "客户编号"),
        ("product", "TEXT", "申请的产品，取值同 `campaigns.product`"),
        ("apply_date", "TEXT", "申请日期"),
        ("status", "TEXT", "`approved` / `rejected`"),
    ]),
    ("card_transactions", "信用卡消费流水，2026-04-01 至 2026-07-31。", [
        ("txn_id", "INTEGER", "交易编号"),
        ("customer_id", "TEXT", "客户编号"),
        ("txn_date", "TEXT", "交易日期"),
        ("amount", "REAL", "金额（SGD）"),
        ("category", "TEXT", "`Dining` / `Groceries` / `Transport` / `Online` / `Travel`"),
    ]),
]

# ---------------------------------------------------------------- questions


def day(s):
    return dt.date.fromisoformat(s)


def iso(x):
    return x.isoformat()


def band(age):
    """Age band used in the targeting analysis."""
    return "21-29" if age < 30 else "30-39" if age < 40 else "40-49" if age < 50 else "50+"


def _rates(campaign_id):
    return TRUE_RATES[campaign_id]["test"], TRUE_RATES[campaign_id]["control"]


def generate(scale: int = 1, seed: int = SEED) -> dict:
    """All six tables as {name: (columns, rows)}. scale multiplies every audience size."""
    if not 1 <= scale <= 30:
        raise ValueError("scale must be between 1 and 30 (customer ids have four digits)")
    rnd = random.Random(seed)

    def rand_date(a, b):
        a, b = day(a), day(b)
        return a + TD(days=rnd.randint(0, (b - a).days))

    # ---------------------------------------------------------------- customers
    customers = []
    for i in range(1, 320 * scale + 1):
        age = int(min(68, max(21, round(rnd.gauss(38, 11)))))
        r = rnd.random()
        if age < 28:
            seg = "Mass" if r < 0.75 else "Affluent"
        elif age < 45:
            seg = "Mass" if r < 0.5 else ("Affluent" if r < 0.85 else "Premier")
        else:
            seg = "Mass" if r < 0.45 else ("Affluent" if r < 0.78 else "Premier")
        join = D(2014, 1, 6) + TD(days=rnd.randint(0, 4300))
        consent = 1 if rnd.random() < 0.82 else 0
        customers.append([f"C{i:04d}", age, seg, iso(join), consent])
    cust = {c[0]: c for c in customers}
    ids = [c[0] for c in customers]
    consented = [c[0] for c in customers if c[4] == 1]

    # ---------------------------------------------------------------- product history (2025 and early 2026)
    apps = []


    def add_app(cid, product, date, status="approved"):
        apps.append([cid, product, iso(date), status])


    cardholders = set()
    for cid in ids:
        if rnd.random() < 0.36:
            add_app(cid, "credit_card", rand_date("2025-01-02", "2025-12-30"))
            cardholders.add(cid)
        elif rnd.random() < 0.10:
            add_app(cid, "credit_card", rand_date("2025-01-02", "2025-12-30"), "rejected")
        for prod, p in (("fixed_deposit", 0.2), ("insurance", 0.1), ("personal_loan", 0.06)):
            if rnd.random() < p:
                add_app(cid, prod, rand_date("2025-01-02", "2025-12-30"))
    for cid in rnd.sample([c for c in ids if c not in cardholders], 6 * scale):
        add_app(cid, "credit_card", rand_date("2026-01-05", "2026-02-25"))
        cardholders.add(cid)

    # ---------------------------------------------------------------- campaigns and targeting
    campaigns = [
        ["CMP01", "Cashback Card Launch", "credit_card", "acquisition", "Email", "2026-03-02", 15000.0],
        ["CMP02", "Fixed Deposit 3.0% Promo", "fixed_deposit", "acquisition", "SMS", "2026-04-06", 6000.0],
        ["CMP03", "Travel Insurance Bundle", "insurance", "acquisition", "App push", "2026-04-14", 4000.0],
        ["CMP04", "Dining Rewards Spend", "credit_card", "usage", "App push", "2026-06-01", 7000.0],
        ["CMP05", "Personal Loan Low Rate", "personal_loan", "acquisition", "Email", "2026-07-06", 9000.0],
        ["CMP06", "Cashback Card Reminder", "credit_card", "acquisition", "SMS", "2026-03-16", 3000.0],
    ]
    camp = {c[0]: c for c in campaigns}
    targets = []


    def assign(camp_id, members, offsets=(0, 1, 2), ctrl=0.2):
        members = list(members)
        rnd.shuffle(members)
        n_ctrl = round(len(members) * ctrl)
        launch = day(camp[camp_id][5])
        out = {}
        for k, cid in enumerate(members):
            g = "control" if k < n_ctrl else "test"
            cd = launch + TD(days=rnd.choice(offsets))
            targets.append([camp_id, cid, g, iso(cd)])
            out[cid] = (g, cd)
        return out


    def convert(members, product, p_test, p_ctrl, late=0.1, rejected=0.06, dup=0.0, days=(0, 30)):
        """Exactly round(p * n) customers per group convert inside the window, so each rate is by design.
        p_test may be a dict by age band. A few extra customers convert too late to count."""
        groups = {}
        for cid, (g, _) in members.items():
            key = (g, band(cust[cid][1]) if g == "test" and isinstance(p_test, dict) else "")
            groups.setdefault(key, []).append(cid)
        conv = {}
        for (g, b), lst in sorted(groups.items()):
            lst = sorted(lst)
            p = (p_test[b] if isinstance(p_test, dict) else p_test) if g == "test" else p_ctrl
            k = round(p * len(lst))
            chosen = rnd.sample(lst, k)
            rest = [c for c in lst if c not in chosen]
            late_ones = rnd.sample(rest, min(len(rest), round(late * k + 0.3))) if late else []
            for cid in lst:
                cd = members[cid][1]
                if cid in chosen or cid in late_ones:
                    gap = rnd.randint(*days) if cid in chosen else rnd.randint(31, 42)
                    dte = cd + TD(days=gap)
                    add_app(cid, product, dte)
                    conv[cid] = dte
                    if dup and rnd.random() < dup:
                        add_app(cid, product, dte + TD(days=rnd.randint(1, 9)))
                elif rnd.random() < rejected:
                    add_app(cid, product, cd + TD(days=rnd.randint(1, 28)), "rejected")
        return conv


    elig01 = [c for c in consented if c not in cardholders]
    m01 = assign("CMP01", rnd.sample(elig01, min(150 * scale, len(elig01))))
    P01 = TRUE_RATES["CMP01"]["test"]
    c01 = convert(m01, "credit_card", P01, TRUE_RATES["CMP01"]["control"])

    aud06 = [c for c, (g, _) in m01.items() if g == "test" and not (c in c01 and c01[c] <= day("2026-03-15"))]
    m06 = assign("CMP06", aud06, offsets=(0,))
    # reminder responders apply after CMP01's own 30-day window has closed
    c06 = convert({c: v for c, v in m06.items() if c not in c01}, "credit_card", *_rates("CMP06"), late=0.0,
                  rejected=0.03, days=(19, 30))

    aud02 = rnd.sample(consented, 140 * scale)
    m02 = assign("CMP02", aud02)
    c02 = convert(m02, "fixed_deposit", *_rates("CMP02"), late=0.08, rejected=0.0, dup=0.25)
    for cid in rnd.sample([c for c, (g, _) in m02.items() if g == "test" and c not in c02], 3 * scale):
        add_app(cid, "fixed_deposit", m02[cid][1] - TD(days=rnd.randint(2, 4)))  # placed just before the SMS

    aud02_set = set(aud02)
    aud03 = rnd.sample(aud02, 70 * scale) + rnd.sample([c for c in consented if c not in aud02_set], 50 * scale)
    m03 = assign("CMP03", aud03)
    c03 = convert(m03, "insurance", *_rates("CMP03"), late=0.1, rejected=0.05)

    m04 = assign("CMP04", [c for c in sorted(cardholders) if cust[c][4] == 1], offsets=(0,))

    m05 = assign("CMP05", rnd.sample(consented, 130 * scale))
    c05 = convert(m05, "personal_loan", *_rates("CMP05"), late=0.1, rejected=0.08)

    targeted_for = {}
    for camp_id, cid, g, cd in targets:
        targeted_for.setdefault(camp[camp_id][2], set()).add(cid)
    for _ in range(22 * scale):  # organic applications, no campaign involved
        prod = rnd.choice(["credit_card", "fixed_deposit", "insurance", "personal_loan"])
        pool = [c for c in ids if c not in targeted_for.get(prod, set())
                and not (prod == "credit_card" and c in cardholders)]
        add_app(rnd.choice(pool), prod, rand_date("2026-03-01", "2026-08-31"))

    # ---------------------------------------------------------------- campaign events (test groups only)
    events = []
    deliver_p = {"Email": 0.93, "App push": 0.90, "SMS": 0.97}
    open_p = {"Email": 0.45, "App push": 0.30}
    conv_sets = {"CMP01": c01, "CMP02": c02, "CMP03": c03, "CMP05": c05, "CMP06": c06}
    for camp_id, cid, g, cd in targets:
        if g != "test":
            continue
        ch = camp[camp_id][4]
        if rnd.random() > deliver_p[ch]:
            continue
        t0 = dt.datetime.combine(day(cd), dt.time(9, 0)) + TD(minutes=rnd.randint(0, 90))
        events.append([camp_id, cid, "delivered", t0])
        keen = cid in conv_sets.get(camp_id, {})
        if ch == "SMS":  # no open tracking for SMS
            if rnd.random() < (0.55 if keen else 0.10):
                events.append([camp_id, cid, "clicked", t0 + TD(minutes=rnd.randint(2, 600))])
            continue
        if rnd.random() < (0.85 if keen else open_p[ch]):
            t1 = t0 + TD(minutes=rnd.randint(5, 1500))
            events.append([camp_id, cid, "opened", t1])
            for _ in range(rnd.choice([0, 0, 0, 1, 1, 2, 3])):  # repeat opens
                events.append([camp_id, cid, "opened", t1 + TD(minutes=rnd.randint(30, 4000))])
            if rnd.random() < (0.7 if keen else 0.25):
                events.append([camp_id, cid, "clicked", t1 + TD(minutes=rnd.randint(1, 30))])
    events.sort(key=lambda e: (e[3], e[1]))
    events = [[a, b, c, t.strftime("%Y-%m-%d %H:%M:%S")] for a, b, c, t in events]

    # ---------------------------------------------------------------- card transactions (Apr to Jul 2026)
    cats = [("Dining", 42, 0.34), ("Groceries", 68, 0.25), ("Transport", 16, 0.20), ("Online", 55, 0.18),
            ("Travel", 280, 0.03)]


    def pick_cat():
        r, acc = rnd.random(), 0.0
        for name, mean, w in cats:
            acc += w
            if r < acc:
                return name, mean
        return cats[-1][0], cats[-1][1]


    txns = []
    m04_test = {c for c, (g, _) in m04.items() if g == "test"}
    start, end, launch04 = day("2026-04-01"), day("2026-07-31"), day("2026-06-01")
    for cid in sorted(cardholders):
        if rnd.random() < 0.15:
            continue  # dormant card, no spend at all
        lam = rnd.uniform(0.12, 0.36)
        d0 = start
        while d0 <= end:
            season = 1.06 if d0 >= launch04 else 1.0
            if rnd.random() < lam * season:
                name, mean = pick_cat()
                txns.append([cid, iso(d0), round(rnd.lognormvariate(math.log(mean), 0.5), 2), name])
            if cid in m04_test and d0 >= launch04 and rnd.random() < lam * 0.45:
                txns.append([cid, iso(d0), round(rnd.lognormvariate(math.log(48), 0.45), 2), "Dining"])
            d0 += TD(days=1)

    apps.sort(key=lambda a: (a[2], a[0], a[1]))
    apps = [[1001 + i] + a for i, a in enumerate(apps)]
    txns.sort(key=lambda t: (t[1], t[0]))
    txns = [[500001 + i] + t for i, t in enumerate(txns)]
    targets.sort(key=lambda t: (t[0], t[1]))


    rows = {"customers": customers, "campaigns": campaigns, "campaign_targets": targets,
            "campaign_events": events, "applications": apps, "card_transactions": txns}
    return {name: (COLUMNS[name], rows[name]) for name in COLUMNS}


def to_sqlite(tables: dict, path: str = ":memory:") -> sqlite3.Connection:
    """Load generated tables into SQLite (in memory by default)."""
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    for name, (cols, rows) in tables.items():
        con.executemany(f"INSERT INTO {name} VALUES ({','.join('?' * len(cols))})", rows)
    con.commit()
    return con
