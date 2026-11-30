"""Builds the Campaign SQL Drills page: fictional bank data, 10 questions, verified reference answers.

Run:  python3 build.py   ->  data.json + campaign-sql-drills.html (from page.template.html)
Every reference answer is executed against the data, and a few "trap" variants are checked to make
sure the common mistakes really give a different result.
"""
import datetime as dt
import json
import math
import random
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
random.seed(20261127)
D, TD = dt.date, dt.timedelta


def day(s):
    return dt.date.fromisoformat(s)


def iso(x):
    return x.isoformat()


def rand_date(a, b):
    a, b = day(a), day(b)
    return a + TD(days=random.randint(0, (b - a).days))


# ---------------------------------------------------------------- customers
customers = []
for i in range(1, 321):
    age = int(min(68, max(21, round(random.gauss(38, 11)))))
    r = random.random()
    if age < 28:
        seg = "Mass" if r < 0.75 else "Affluent"
    elif age < 45:
        seg = "Mass" if r < 0.5 else ("Affluent" if r < 0.85 else "Premier")
    else:
        seg = "Mass" if r < 0.45 else ("Affluent" if r < 0.78 else "Premier")
    join = D(2014, 1, 6) + TD(days=random.randint(0, 4300))
    consent = 1 if random.random() < 0.82 else 0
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
    if random.random() < 0.36:
        add_app(cid, "credit_card", rand_date("2025-01-02", "2025-12-30"))
        cardholders.add(cid)
    elif random.random() < 0.10:
        add_app(cid, "credit_card", rand_date("2025-01-02", "2025-12-30"), "rejected")
    for prod, p in (("fixed_deposit", 0.2), ("insurance", 0.1), ("personal_loan", 0.06)):
        if random.random() < p:
            add_app(cid, prod, rand_date("2025-01-02", "2025-12-30"))
for cid in random.sample([c for c in ids if c not in cardholders], 6):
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
    random.shuffle(members)
    n_ctrl = round(len(members) * ctrl)
    launch = day(camp[camp_id][5])
    out = {}
    for k, cid in enumerate(members):
        g = "control" if k < n_ctrl else "test"
        cd = launch + TD(days=random.choice(offsets))
        targets.append([camp_id, cid, g, iso(cd)])
        out[cid] = (g, cd)
    return out


def band(age):
    return "21-29" if age < 30 else "30-39" if age < 40 else "40-49" if age < 50 else "50+"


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
        chosen = random.sample(lst, k)
        rest = [c for c in lst if c not in chosen]
        late_ones = random.sample(rest, min(len(rest), round(late * k + 0.3))) if late else []
        for cid in lst:
            cd = members[cid][1]
            if cid in chosen or cid in late_ones:
                gap = random.randint(*days) if cid in chosen else random.randint(31, 42)
                dte = cd + TD(days=gap)
                add_app(cid, product, dte)
                conv[cid] = dte
                if dup and random.random() < dup:
                    add_app(cid, product, dte + TD(days=random.randint(1, 9)))
            elif random.random() < rejected:
                add_app(cid, product, cd + TD(days=random.randint(1, 28)), "rejected")
    return conv


elig01 = [c for c in consented if c not in cardholders]
m01 = assign("CMP01", random.sample(elig01, min(150, len(elig01))))
P01 = {"21-29": 0.24, "30-39": 0.15, "40-49": 0.08, "50+": 0.06}
c01 = convert(m01, "credit_card", P01, 0.035)

aud06 = [c for c, (g, _) in m01.items() if g == "test" and not (c in c01 and c01[c] <= day("2026-03-15"))]
m06 = assign("CMP06", aud06, offsets=(0,))
# reminder responders apply after CMP01's own 30-day window has closed
c06 = convert({c: v for c, v in m06.items() if c not in c01}, "credit_card", 0.12, 0.0, late=0.0,
              rejected=0.03, days=(19, 30))

aud02 = random.sample(consented, 140)
m02 = assign("CMP02", aud02)
c02 = convert(m02, "fixed_deposit", 0.16, 0.06, late=0.08, rejected=0.0, dup=0.25)
for cid in random.sample([c for c, (g, _) in m02.items() if g == "test" and c not in c02], 3):
    add_app(cid, "fixed_deposit", m02[cid][1] - TD(days=random.randint(2, 4)))  # placed just before the SMS

aud03 = random.sample(aud02, 70) + random.sample([c for c in consented if c not in aud02], 50)
m03 = assign("CMP03", aud03)
c03 = convert(m03, "insurance", 0.10, 0.05, late=0.1, rejected=0.05)

m04 = assign("CMP04", [c for c in sorted(cardholders) if cust[c][4] == 1], offsets=(0,))

m05 = assign("CMP05", random.sample(consented, 130))
c05 = convert(m05, "personal_loan", 0.035, 0.06, late=0.1, rejected=0.08)

targeted_for = {}
for camp_id, cid, g, cd in targets:
    targeted_for.setdefault(camp[camp_id][2], set()).add(cid)
for _ in range(22):  # organic applications, no campaign involved
    prod = random.choice(["credit_card", "fixed_deposit", "insurance", "personal_loan"])
    pool = [c for c in ids if c not in targeted_for.get(prod, set())
            and not (prod == "credit_card" and c in cardholders)]
    add_app(random.choice(pool), prod, rand_date("2026-03-01", "2026-08-31"))

# ---------------------------------------------------------------- campaign events (test groups only)
events = []
deliver_p = {"Email": 0.93, "App push": 0.90, "SMS": 0.97}
open_p = {"Email": 0.45, "App push": 0.30}
conv_sets = {"CMP01": c01, "CMP02": c02, "CMP03": c03, "CMP05": c05, "CMP06": c06}
for camp_id, cid, g, cd in targets:
    if g != "test":
        continue
    ch = camp[camp_id][4]
    if random.random() > deliver_p[ch]:
        continue
    t0 = dt.datetime.combine(day(cd), dt.time(9, 0)) + TD(minutes=random.randint(0, 90))
    events.append([camp_id, cid, "delivered", t0])
    keen = cid in conv_sets.get(camp_id, {})
    if ch == "SMS":  # no open tracking for SMS
        if random.random() < (0.55 if keen else 0.10):
            events.append([camp_id, cid, "clicked", t0 + TD(minutes=random.randint(2, 600))])
        continue
    if random.random() < (0.85 if keen else open_p[ch]):
        t1 = t0 + TD(minutes=random.randint(5, 1500))
        events.append([camp_id, cid, "opened", t1])
        for _ in range(random.choice([0, 0, 0, 1, 1, 2, 3])):  # repeat opens
            events.append([camp_id, cid, "opened", t1 + TD(minutes=random.randint(30, 4000))])
        if random.random() < (0.7 if keen else 0.25):
            events.append([camp_id, cid, "clicked", t1 + TD(minutes=random.randint(1, 30))])
events.sort(key=lambda e: (e[3], e[1]))
events = [[a, b, c, t.strftime("%Y-%m-%d %H:%M:%S")] for a, b, c, t in events]

# ---------------------------------------------------------------- card transactions (Apr to Jul 2026)
cats = [("Dining", 42, 0.34), ("Groceries", 68, 0.25), ("Transport", 16, 0.20), ("Online", 55, 0.18),
        ("Travel", 280, 0.03)]


def pick_cat():
    r, acc = random.random(), 0.0
    for name, mean, w in cats:
        acc += w
        if r < acc:
            return name, mean
    return cats[-1][0], cats[-1][1]


txns = []
m04_test = {c for c, (g, _) in m04.items() if g == "test"}
start, end, launch04 = day("2026-04-01"), day("2026-07-31"), day("2026-06-01")
for cid in sorted(cardholders):
    if random.random() < 0.15:
        continue  # dormant card, no spend at all
    lam = random.uniform(0.12, 0.36)
    d0 = start
    while d0 <= end:
        season = 1.06 if d0 >= launch04 else 1.0
        if random.random() < lam * season:
            name, mean = pick_cat()
            txns.append([cid, iso(d0), round(random.lognormvariate(math.log(mean), 0.5), 2), name])
        if cid in m04_test and d0 >= launch04 and random.random() < lam * 0.45:
            txns.append([cid, iso(d0), round(random.lognormvariate(math.log(48), 0.45), 2), "Dining"])
        d0 += TD(days=1)

apps.sort(key=lambda a: (a[2], a[0], a[1]))
apps = [[1001 + i] + a for i, a in enumerate(apps)]
txns.sort(key=lambda t: (t[1], t[0]))
txns = [[500001 + i] + t for i, t in enumerate(txns)]
targets.sort(key=lambda t: (t[0], t[1]))

# ---------------------------------------------------------------- schema and docs
SCHEMA = """CREATE TABLE customers (customer_id TEXT PRIMARY KEY, age INTEGER, segment TEXT, join_date TEXT, marketing_consent INTEGER);
CREATE TABLE campaigns (campaign_id TEXT PRIMARY KEY, campaign_name TEXT, product TEXT, objective TEXT, channel TEXT, launch_date TEXT, cost REAL);
CREATE TABLE campaign_targets (campaign_id TEXT, customer_id TEXT, group_flag TEXT, contact_date TEXT);
CREATE TABLE campaign_events (campaign_id TEXT, customer_id TEXT, event_type TEXT, event_time TEXT);
CREATE TABLE applications (app_id INTEGER PRIMARY KEY, customer_id TEXT, product TEXT, apply_date TEXT, status TEXT);
CREATE TABLE card_transactions (txn_id INTEGER PRIMARY KEY, customer_id TEXT, txn_date TEXT, amount REAL, category TEXT);"""

TABLES = {
    "customers": (["customer_id", "age", "segment", "join_date", "marketing_consent"], customers),
    "campaigns": (["campaign_id", "campaign_name", "product", "objective", "channel", "launch_date", "cost"], campaigns),
    "campaign_targets": (["campaign_id", "customer_id", "group_flag", "contact_date"], targets),
    "campaign_events": (["campaign_id", "customer_id", "event_type", "event_time"], events),
    "applications": (["app_id", "customer_id", "product", "apply_date", "status"], apps),
    "card_transactions": (["txn_id", "customer_id", "txn_date", "amount", "category"], txns),
}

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
CONV_CTE = """conv AS (
  SELECT t.campaign_id, t.group_flag, t.customer_id,
         MAX(CASE WHEN a.app_id IS NOT NULL THEN 1 ELSE 0 END) AS converted
  FROM campaign_targets t
  JOIN campaigns c ON c.campaign_id = t.campaign_id
  LEFT JOIN applications a
         ON a.customer_id = t.customer_id
        AND a.product = c.product
        AND a.status = 'approved'
        AND a.apply_date BETWEEN t.contact_date AND date(t.contact_date, '+30 days')
  WHERE c.objective = 'acquisition'
  GROUP BY t.campaign_id, t.group_flag, t.customer_id
)"""

QUESTIONS = [
    dict(
        id=1, level=1, title="活动概览", tags=["JOIN", "条件聚合"],
        scene="市场部想先看一眼 2026 年所有营销活动的规模。",
        task="对每个活动，统计目标客户总数、实验组（`test`）人数和对照组（`control`）人数。",
        en="For each campaign, show how many customers were targeted, and the size of the test and control groups.",
        output=["campaign_id", "campaign_name", "channel", "targeted", "test_size", "control_size"],
        order="按 campaign_id 升序",
        hints=["`campaign_targets` 每行是一位客户在一个活动里的分组。先 JOIN `campaigns` 拿到活动名称和渠道。",
               "用 `SUM(CASE WHEN group_flag = 'test' THEN 1 ELSE 0 END)`，在一次 GROUP BY 里同时数出两组人数。"],
        answer="""SELECT c.campaign_id,
       c.campaign_name,
       c.channel,
       COUNT(*) AS targeted,
       SUM(CASE WHEN t.group_flag = 'test'    THEN 1 ELSE 0 END) AS test_size,
       SUM(CASE WHEN t.group_flag = 'control' THEN 1 ELSE 0 END) AS control_size
FROM campaigns c
JOIN campaign_targets t ON t.campaign_id = c.campaign_id
GROUP BY c.campaign_id, c.campaign_name, c.channel
ORDER BY c.campaign_id;""",
        points=["条件聚合 `SUM(CASE WHEN …)` 是营销分析里最常用的写法，一次扫描就能把多个指标并排算出来。",
                "GROUP BY 要列出 SELECT 里所有非聚合列。SQLite 和 MySQL 允许省略，SQL Server、Oracle 和 PostgreSQL 会报错，面试时最好写全。"],
        followups=[
            dict(q="为什么每个活动都要留对照组？",
                 a="对照组不接触营销，用来估计『没有这次活动也会发生的转化』。实验组减去对照组，才是活动真正带来的增量。"),
            dict(q="对照组留多大比例合适？",
                 a="常见是 10%–20%。太小，结果的随机波动大；太大，少触达的客户多，损失收入。严谨的做法是按想检测出的最小增量做样本量计算。"),
        ],
    ),
    dict(
        id=2, level=1, title="选客名单", tags=["NOT EXISTS", "筛选条件"],
        scene="新信用卡活动上线前，需要一份合规的目标客户名单。",
        task="找出同时满足以下条件的客户：同意接收营销（`marketing_consent = 1`）；年龄 25–40 岁（含两端）；客户分层是 `Affluent` 或 `Premier`；在 2026-03-01 之前没有获批的信用卡（`product = 'credit_card'` 且 `status = 'approved'`）。",
        en="Pull a target list for a new credit card campaign: consented customers aged 25 to 40, in the Affluent or Premier segments, who did not hold an approved credit card before 1 March 2026.",
        output=["customer_id", "age", "segment"],
        order="按 customer_id 升序",
        hints=["『没有某样东西』用 `NOT EXISTS`，或者 LEFT JOIN 之后筛选右表 `IS NULL`。",
               "被拒（`rejected`）的申请不代表持有信用卡，不要把这些客户排除掉。"],
        answer="""SELECT cu.customer_id, cu.age, cu.segment
FROM customers cu
WHERE cu.marketing_consent = 1
  AND cu.age BETWEEN 25 AND 40
  AND cu.segment IN ('Affluent', 'Premier')
  AND NOT EXISTS (
        SELECT 1
        FROM applications a
        WHERE a.customer_id = cu.customer_id
          AND a.product = 'credit_card'
          AND a.status = 'approved'
          AND a.apply_date < '2026-03-01')
ORDER BY cu.customer_id;""",
        points=["`NOT EXISTS` 最稳妥。`NOT IN` 遇到子查询结果里有 NULL 时会一行都不返回，是经典陷阱。",
                "如果用 LEFT JOIN … IS NULL，筛选申请的条件（产品、状态、日期）必须写在 ON 里。",
                "`BETWEEN` 包含两端：`age BETWEEN 25 AND 40` 包括 25 岁和 40 岁。"],
        followups=[
            dict(q="除了 marketing consent，在新加坡发营销短信或打电话还要注意什么？",
                 a="要查 PDPC 的 Do Not Call（DNC）登记册。登记过的号码不能发营销短信或打营销电话，除非客户以书面等形式给出了明确同意。"),
            dict(q="名单太大、预算只够触达一半人，怎么选？",
                 a="用倾向模型给每个人打分，优先触达分数高的人。更进一步可以用 uplift 模型，挑出『因为被触达才会转化』的人，而不是本来就会转化的人。"),
        ],
    ),
    dict(
        id=3, level=1, title="邮件漏斗", tags=["COUNT DISTINCT", "整数除法"],
        scene="CMP01 是一封邮件活动，市场部想知道邮件在哪一步流失最多。",
        task="只看 CMP01 的实验组，统计目标人数、送达人数、打开人数、点击人数，以及打开率（opened / delivered）和点击率（clicked / delivered）。比率保留 4 位小数。",
        en="For the test group of CMP01, build the email funnel: targeted, delivered, opened and clicked customers, plus the open rate and click rate over delivered.",
        output=["targeted", "delivered", "opened", "clicked", "open_rate", "click_rate"],
        order="只有一行",
        hints=["同一位客户可能多次打开邮件，`campaign_events` 里会有重复的 `opened` 记录。数的是『人』，所以用 `COUNT(DISTINCT …)`。",
               "`COUNT(DISTINCT CASE WHEN event_type = 'opened' THEN customer_id END)` 只数打开过的人。",
               "两个整数相除，SQLite 会得到 0。先乘以 `1.0` 再除。"],
        answer="""SELECT COUNT(DISTINCT t.customer_id) AS targeted,
       COUNT(DISTINCT CASE WHEN e.event_type = 'delivered' THEN e.customer_id END) AS delivered,
       COUNT(DISTINCT CASE WHEN e.event_type = 'opened'    THEN e.customer_id END) AS opened,
       COUNT(DISTINCT CASE WHEN e.event_type = 'clicked'   THEN e.customer_id END) AS clicked,
       ROUND(1.0 * COUNT(DISTINCT CASE WHEN e.event_type = 'opened'    THEN e.customer_id END)
                 / COUNT(DISTINCT CASE WHEN e.event_type = 'delivered' THEN e.customer_id END), 4) AS open_rate,
       ROUND(1.0 * COUNT(DISTINCT CASE WHEN e.event_type = 'clicked'   THEN e.customer_id END)
                 / COUNT(DISTINCT CASE WHEN e.event_type = 'delivered' THEN e.customer_id END), 4) AS click_rate
FROM campaign_targets t
LEFT JOIN campaign_events e
       ON e.campaign_id = t.campaign_id
      AND e.customer_id = t.customer_id
WHERE t.campaign_id = 'CMP01'
  AND t.group_flag = 'test';""",
        points=["`COUNT(DISTINCT CASE WHEN …)` 可以在一次查询里算出整个漏斗。",
                "整数除法是面试里最常见的失分点：SQLite、SQL Server 和 PostgreSQL 里整数相除会截掉小数，MySQL 和 Oracle 不会。",
                "从 `campaign_targets` 出发再 LEFT JOIN 事件表，没有任何事件的客户也会算进 targeted。"],
        followups=[
            dict(q="打开率很低，可能是什么原因？",
                 a="标题不吸引人、发送时间不对、进了垃圾箱，或者打开追踪本身失效（比如邮件客户端屏蔽了追踪像素）。可以用 A/B 测试比较不同的标题和发送时间。"),
            dict(q="为什么短信活动没有打开率？",
                 a="短信无法追踪是否被阅读，只能追踪送达和链接点击。所以不同渠道之间不能直接比较打开率。"),
        ],
    ),
    dict(
        id=4, level=2, title="30 天转化率", tags=["LEFT JOIN", "日期窗口"],
        scene="活动结束后，要回答最核心的问题：活动有没有带来转化？",
        task="对 CMP01，分实验组和对照组，统计人数、转化人数和转化率（保留 4 位小数）。转化的定义：从 `contact_date` 当天到之后 30 天内（含第 30 天），有一笔获批（`approved`）的信用卡申请。",
        en="For CMP01, compare the 30-day conversion rate of the test and control groups. A conversion is an approved credit card application within 30 days of the contact date.",
        output=["group_flag", "customers", "converted", "conv_rate"],
        order="按 group_flag 升序（control 在前）",
        hints=["从 `campaign_targets` 出发 LEFT JOIN `applications`。用 INNER JOIN 的话，没有转化的客户会被丢掉，转化率会变成 100%。",
               "产品、状态、日期窗口这三个条件都要写在 ON 里，不能写在 WHERE 里。",
               "SQLite 里『30 天后』写成 `date(contact_date, '+30 days')`。"],
        answer="""SELECT t.group_flag,
       COUNT(DISTINCT t.customer_id) AS customers,
       COUNT(DISTINCT a.customer_id) AS converted,
       ROUND(1.0 * COUNT(DISTINCT a.customer_id)
                 / COUNT(DISTINCT t.customer_id), 4) AS conv_rate
FROM campaign_targets t
LEFT JOIN applications a
       ON a.customer_id = t.customer_id
      AND a.product = 'credit_card'
      AND a.status = 'approved'
      AND a.apply_date BETWEEN t.contact_date AND date(t.contact_date, '+30 days')
WHERE t.campaign_id = 'CMP01'
GROUP BY t.group_flag
ORDER BY t.group_flag;""",
        points=["这是营销分析的核心题型。LEFT JOIN 之后在 WHERE 里过滤右表，LEFT JOIN 就退化成了 INNER JOIN。",
                "用 `COUNT(DISTINCT a.customer_id)` 数转化人数，因为一位客户可能有多笔申请。",
                "对照组的 `contact_date` 是参考日期，用同样的窗口计算，两组才可比。"],
        followups=[
            dict(q="为什么定 30 天窗口？窗口长短有什么影响？",
                 a="窗口要匹配产品的决策周期。太短会漏掉慢热的转化，太长会混进和活动无关的自然转化。可以画累计转化曲线，看它什么时候趋于平稳。"),
            dict(q="实验组转化率比对照组高，就能说活动有效吗？",
                 a="还要看差异是否显著，可以做两比例 z 检验或卡方检验。样本量小的时候，置信区间会很宽。"),
        ],
    ),
    dict(
        id=5, level=2, title="所有活动的 uplift", tags=["CTE", "条件平均"],
        scene="管理层想横向比较所有获客活动的效果。",
        task="对所有 `objective = 'acquisition'` 的活动，计算实验组转化率、对照组转化率和 uplift（实验组 − 对照组），都保留 4 位小数。转化定义同上一题，但产品用每个活动自己的 `campaigns.product`。",
        en="For every acquisition campaign, calculate the test conversion rate, the control conversion rate and the uplift. Use each campaign's own product for the conversion.",
        output=["campaign_id", "test_rate", "control_rate", "uplift"],
        order="按 uplift 从高到低",
        hints=["先在 CTE 里给每个『活动 × 客户』打一个 0/1 的 converted 标记：GROUP BY 之后用 `MAX(CASE WHEN a.app_id IS NOT NULL THEN 1 ELSE 0 END)`。",
               "0/1 标记的平均值就是转化率：`AVG(CASE WHEN group_flag = 'test' THEN converted END)`。条件不满足时 CASE 返回 NULL，AVG 会自动忽略。",
               "JOIN 条件里写 `a.product = c.product`，每个活动按自己的产品算转化。"],
        answer="WITH " + CONV_CTE + """,
rates AS (
  SELECT campaign_id,
         AVG(CASE WHEN group_flag = 'test'    THEN converted END) AS test_rate,
         AVG(CASE WHEN group_flag = 'control' THEN converted END) AS control_rate
  FROM conv
  GROUP BY campaign_id
)
SELECT campaign_id,
       ROUND(test_rate, 4)                AS test_rate,
       ROUND(control_rate, 4)             AS control_rate,
       ROUND(test_rate - control_rate, 4) AS uplift
FROM rates
ORDER BY uplift DESC;""",
        points=["分两步写：先在客户层面打标记，再在活动层面汇总。直接在一层里 COUNT，很容易被重复申请放大。",
                "`AVG(CASE WHEN … THEN x END)` 是条件平均的标准写法，不需要写 ELSE。",
                "uplift 为负，说明对照组转化更高：可能活动无效，也可能只是样本小、随机波动。"],
        followups=[
            dict(q="CMP06 是 CMP01 的提醒短信，两个活动的转化会不会重复计算？",
                 a="会。同一位客户可能同时落在两个活动的窗口里，单看每个活动的 uplift 会高估总效果。第 8 题的归因就是处理这个问题的。"),
            dict(q="向不懂统计的管理层汇报，怎么讲 uplift？",
                 a="换成具体人数：『每触达 100 位客户，活动多带来大约 X 张新卡』，比百分点更直观。"),
        ],
    ),
    dict(
        id=6, level=2, title="哪个年龄段反应最好", tags=["CASE 分段", "GROUP BY"],
        scene="下一轮信用卡活动想收窄目标人群，需要知道哪个年龄段转化最好。",
        task="只看 CMP01 的实验组，把客户分成 4 个年龄段：`21-29`、`30-39`、`40-49`、`50+`，统计每段的人数、转化人数和转化率（保留 4 位小数）。转化定义同第 4 题。",
        en="Within the CMP01 test group, break down the conversion rate by age band: 21-29, 30-39, 40-49 and 50 plus.",
        output=["age_band", "customers", "converted", "conv_rate"],
        order="按 conv_rate 从高到低",
        hints=["用 `CASE WHEN age < 30 THEN '21-29' WHEN age < 40 THEN '30-39' … END` 分段。CASE 按顺序判断，第一个满足的分支生效。",
               "先在客户层面算出 converted（0 或 1），再按年龄段汇总。"],
        answer="""WITH base AS (
  SELECT t.customer_id,
         CASE WHEN cu.age < 30 THEN '21-29'
              WHEN cu.age < 40 THEN '30-39'
              WHEN cu.age < 50 THEN '40-49'
              ELSE '50+' END AS age_band,
         MAX(CASE WHEN a.app_id IS NOT NULL THEN 1 ELSE 0 END) AS converted
  FROM campaign_targets t
  JOIN customers cu ON cu.customer_id = t.customer_id
  LEFT JOIN applications a
         ON a.customer_id = t.customer_id
        AND a.product = 'credit_card'
        AND a.status = 'approved'
        AND a.apply_date BETWEEN t.contact_date AND date(t.contact_date, '+30 days')
  WHERE t.campaign_id = 'CMP01'
    AND t.group_flag = 'test'
  GROUP BY t.customer_id, age_band
)
SELECT age_band,
       COUNT(*) AS customers,
       SUM(converted) AS converted,
       ROUND(1.0 * SUM(converted) / COUNT(*), 4) AS conv_rate
FROM base
GROUP BY age_band
ORDER BY conv_rate DESC;""",
        points=["CASE 的分支顺序很重要：从小到大写 `age < 30`、`age < 40`，就不用再写下界。",
                "SQLite、MySQL 和 PostgreSQL 允许在 GROUP BY 里直接用别名 `age_band`；SQL Server 和较老版本的 Oracle 不行，要重复写 CASE 或者套一层子查询。",
                "分群结果只说明相关，不等于因果：年轻人转化高，也可能是因为他们本来就更需要信用卡。"],
        followups=[
            dict(q="年轻人转化率最高，下次只发给年轻人就行了吗？",
                 a="不一定。转化率高不代表增量高，要同时看各年龄段对照组的转化率，算分群 uplift。还要看客户价值，比如年轻客户的刷卡金额可能偏低。"),
            dict(q="某个年龄段人数很少，结论可靠吗？",
                 a="不可靠，小样本的转化率波动很大。汇报时要同时给出人数，必要时把相邻的段合并。"),
        ],
    ),
    dict(
        id=7, level=3, title="接触疲劳", tags=["LAG", "日期差"],
        scene="有客户投诉『两周内收到好几条营销信息』。业务规定：同一位客户两次营销接触至少间隔 14 天。",
        task="只看实验组（真正被触达的客户），按客户把接触按 `contact_date` 排序，找出距离该客户上一次接触不足 14 天的记录。返回客户、上一个活动、当前活动、两次日期和间隔天数。",
        en="Using test-group contacts only, find every contact that came less than 14 days after the same customer's previous contact.",
        output=["customer_id", "prev_campaign", "campaign_id", "prev_date", "contact_date", "days_gap"],
        order="按 customer_id、contact_date 升序",
        hints=["`LAG(contact_date) OVER (PARTITION BY customer_id ORDER BY contact_date)` 取同一客户的上一次接触日期。",
               "窗口函数的结果不能直接写在 WHERE 里，要先放进 CTE 或子查询。",
               "SQLite 里日期差用 `julianday(a) - julianday(b)`。注意是『不足 14 天』，正好 14 天不算。"],
        answer="""WITH seq AS (
  SELECT customer_id,
         campaign_id,
         contact_date,
         LAG(campaign_id)  OVER (PARTITION BY customer_id ORDER BY contact_date) AS prev_campaign,
         LAG(contact_date) OVER (PARTITION BY customer_id ORDER BY contact_date) AS prev_date
  FROM campaign_targets
  WHERE group_flag = 'test'
)
SELECT customer_id,
       prev_campaign,
       campaign_id,
       prev_date,
       contact_date,
       CAST(julianday(contact_date) - julianday(prev_date) AS INTEGER) AS days_gap
FROM seq
WHERE prev_date IS NOT NULL
  AND julianday(contact_date) - julianday(prev_date) < 14
ORDER BY customer_id, contact_date;""",
        points=["LAG 和 LEAD 是比较前后两条记录的标准工具，比自连接简洁很多。",
                "每位客户的第一次接触没有上一条，LAG 返回 NULL，要过滤掉。",
                "边界要问清楚：『间隔 14 天』是 `< 14` 还是 `<= 14`。面试时主动确认口径会加分。"],
        followups=[
            dict(q="如果要在发送前就避免这种情况，怎么做？",
                 a="建一张统一的接触历史表（contact history），所有活动选客时都排除过去 14 天内已被触达的客户。"),
            dict(q="同一位客户同时被两个活动选中怎么办？",
                 a="需要活动优先级规则，比如按预期价值或业务优先级排序，只保留优先级最高的那个活动。"),
        ],
    ),
    dict(
        id=8, level=3, title="末次触达归因", tags=["ROW_NUMBER", "COALESCE"],
        scene="一位客户可能先后收到 CMP01 的邮件和 CMP06 的短信，然后才申请信用卡。功劳该算给谁？",
        task="对 2026 年所有获批的申请，找出同一客户、同一产品、在申请前 30 天内（`contact_date ≤ apply_date ≤ contact_date + 30 天`）的实验组获客活动接触（`objective = 'acquisition'`）。按『末次触达』规则，把每笔申请归给最近的一次接触；找不到接触的申请记为 `'ORGANIC'`。统计每个活动归因到的申请数。",
        en="Attribute every approved 2026 application to the most recent acquisition campaign contact for the same product within the previous 30 days. Applications with no such contact count as ORGANIC.",
        output=["campaign_id", "attributed_apps"],
        order="按 campaign_id 升序（ORGANIC 自然排在最后）",
        hints=["先建一个 CTE：实验组接触 JOIN `campaigns`，带上 product，只保留 acquisition 活动。",
               "`applications` LEFT JOIN 这个 CTE，再用 `ROW_NUMBER() OVER (PARTITION BY app_id ORDER BY contact_date DESC)`，`rn = 1` 就是最近一次接触。",
               "没有匹配的申请也会有一行 `rn = 1`，它的 campaign_id 是 NULL，用 `COALESCE(campaign_id, 'ORGANIC')`。"],
        answer="""WITH contacts AS (
  SELECT t.customer_id, t.campaign_id, t.contact_date, c.product
  FROM campaign_targets t
  JOIN campaigns c ON c.campaign_id = t.campaign_id
  WHERE t.group_flag = 'test'
    AND c.objective = 'acquisition'
),
ranked AS (
  SELECT a.app_id,
         ct.campaign_id,
         ROW_NUMBER() OVER (PARTITION BY a.app_id
                            ORDER BY ct.contact_date DESC) AS rn
  FROM applications a
  LEFT JOIN contacts ct
         ON ct.customer_id = a.customer_id
        AND ct.product = a.product
        AND a.apply_date BETWEEN ct.contact_date AND date(ct.contact_date, '+30 days')
  WHERE a.status = 'approved'
    AND a.apply_date >= '2026-01-01'
)
SELECT COALESCE(campaign_id, 'ORGANIC') AS campaign_id,
       COUNT(*) AS attributed_apps
FROM ranked
WHERE rn = 1
GROUP BY COALESCE(campaign_id, 'ORGANIC')
ORDER BY campaign_id;""",
        points=["`ROW_NUMBER` 加 `rn = 1` 是『每组取一条』的通用写法：最近一次、最大一笔、第一次购买都可以这样写。",
                "用 LEFT JOIN 保留没有接触的申请，否则 ORGANIC 这一行就会消失。",
                "末次触达简单易懂，但会低估前面的活动。多触点归因还有首次触达、线性分配等规则。"],
        followups=[
            dict(q="末次触达归因有什么问题？",
                 a="它把功劳全给最后一次接触。像 CMP01 这种先激发兴趣的活动会被低估，CMP06 这种提醒会被高估。要衡量增量，实验组和对照组的 uplift 更可靠。"),
            dict(q="ROW_NUMBER、RANK 和 DENSE_RANK 有什么区别？",
                 a="区别在并列时：ROW_NUMBER 仍然给 1、2、3；RANK 给 1、1、3；DENSE_RANK 给 1、1、2。每组只取一条时用 ROW_NUMBER。"),
        ],
    ),
    dict(
        id=9, level=3, title="刷卡消费提升", tags=["双重差分", "COALESCE"],
        scene="CMP04 是给现有持卡人的餐饮消费活动，目标是让大家多刷卡，而不是开新卡。",
        task="对 CMP04 的每个组，先算每位客户在 `contact_date` 之前 30 天（`contact_date − 30 天 ≤ txn_date < contact_date`）和之后 30 天（`contact_date ≤ txn_date < contact_date + 30 天`）的消费总额，再求组内平均，以及变化（之后 − 之前）。没有交易的客户消费记为 0，也要算进平均。金额保留 2 位小数。",
        en="For CMP04, compare average card spend per customer in the 30 days before and after the contact date, for test and control. Customers with no spend count as zero.",
        output=["group_flag", "customers", "avg_before", "avg_after", "change"],
        order="按 group_flag 升序",
        hints=["从 `campaign_targets` 出发 LEFT JOIN `card_transactions`，用 `SUM(CASE WHEN 日期在窗口内 THEN amount END)` 分别算前后两段。",
               "没有交易时 SUM 返回 NULL，用 `COALESCE(…, 0)` 变成 0。否则 AVG 会把这些人排除在外，平均值被抬高。",
               "日期区间用 `>=` 开始、`<` 结束，边界那天就不会被算两次。"],
        answer="""WITH per_customer AS (
  SELECT t.group_flag,
         t.customer_id,
         COALESCE(SUM(CASE WHEN x.txn_date >= date(t.contact_date, '-30 days')
                            AND x.txn_date <  t.contact_date
                           THEN x.amount END), 0) AS spend_before,
         COALESCE(SUM(CASE WHEN x.txn_date >= t.contact_date
                            AND x.txn_date <  date(t.contact_date, '+30 days')
                           THEN x.amount END), 0) AS spend_after
  FROM campaign_targets t
  LEFT JOIN card_transactions x ON x.customer_id = t.customer_id
  WHERE t.campaign_id = 'CMP04'
  GROUP BY t.group_flag, t.customer_id
)
SELECT group_flag,
       COUNT(*) AS customers,
       ROUND(AVG(spend_before), 2) AS avg_before,
       ROUND(AVG(spend_after), 2)  AS avg_after,
       ROUND(AVG(spend_after) - AVG(spend_before), 2) AS change
FROM per_customer
GROUP BY group_flag
ORDER BY group_flag;""",
        points=["这就是双重差分（difference-in-differences）：活动效果 ≈ 实验组的变化 − 对照组的变化。减掉对照组的变化，可以去掉季节性等共同因素。",
                "『没有交易记为 0』最容易漏：AVG 会忽略 NULL，结果就只代表活跃客户了。",
                "汇总之前不要先 ROUND，最后再保留小数，避免舍入误差累积。"],
        followups=[
            dict(q="根据结果，CMP04 给每位客户带来了多少增量消费？",
                 a="用实验组的 change 减去对照组的 change。对照组的变化代表没有活动时的自然波动（比如季节性），只看实验组前后的变化会把这部分也算成活动效果。"),
            dict(q="有几位客户消费特别大，会影响结论吗？",
                 a="会，平均值对极端值很敏感。可以同时看中位数，或者对金额做截尾（winsorize），比如把超过 99 分位的值截到 99 分位。"),
        ],
    ),
    dict(
        id=10, level=3, title="每个增量转化的成本", tags=["多个 CTE", "NULL 处理"],
        scene="预算有限，财务想知道每个获客活动『多带来一位客户』要花多少钱。",
        task="对所有获客活动（`objective = 'acquisition'`），计算实验组人数、活动成本、增量转化数 = (实验组转化率 − 对照组转化率) × 实验组人数（保留 2 位小数），以及每个增量转化的成本 = cost / 增量转化数（保留 2 位小数）。增量 ≤ 0 时，成本记为 NULL。转化定义同第 5 题。",
        en="For each acquisition campaign, estimate the incremental conversions and the cost per incremental conversion. Show NULL when the campaign has no positive uplift.",
        output=["campaign_id", "test_size", "cost", "incremental_conv", "cost_per_incremental"],
        order="按 cost_per_incremental 从低到高，NULL 排在最后",
        hints=["可以直接复用第 5 题的 CTE，再多算一个 test_size。",
               "用 `CASE WHEN test_rate > control_rate THEN … END` 处理增量 ≤ 0 的情况。CASE 没有 ELSE 时默认返回 NULL。",
               "SQLite 里升序时 NULL 默认排在最前。`ORDER BY cost_per_incremental IS NULL, cost_per_incremental` 可以把 NULL 放到最后。"],
        answer="WITH " + CONV_CTE + """,
agg AS (
  SELECT campaign_id,
         SUM(CASE WHEN group_flag = 'test' THEN 1 ELSE 0 END)   AS test_size,
         AVG(CASE WHEN group_flag = 'test'    THEN converted END) AS test_rate,
         AVG(CASE WHEN group_flag = 'control' THEN converted END) AS control_rate
  FROM conv
  GROUP BY campaign_id
)
SELECT g.campaign_id,
       g.test_size,
       c.cost,
       ROUND((g.test_rate - g.control_rate) * g.test_size, 2) AS incremental_conv,
       CASE WHEN g.test_rate > g.control_rate
            THEN ROUND(c.cost / ((g.test_rate - g.control_rate) * g.test_size), 2)
       END AS cost_per_incremental
FROM agg g
JOIN campaigns c ON c.campaign_id = g.campaign_id
ORDER BY cost_per_incremental IS NULL, cost_per_incremental;""",
        points=["用多个 CTE 一步步搭建，是写复杂查询最清楚的方式，面试官也更容易跟上你的思路。",
                "除以 0 或除以负数没有业务意义，要提前用 CASE 或 `NULLIF` 处理。",
                "NULL 的默认排序各数据库不同：升序时 PostgreSQL 和 Oracle 把 NULL 放最后，SQLite、MySQL 和 SQL Server 放最前。"],
        followups=[
            dict(q="成本最低的活动就是最好的吗？",
                 a="不一定。还要看每位新客户带来的价值，比如信用卡一年的收入、存款的利差，比较的是 ROI，而不只是成本。"),
            dict(q="CMP05 的 uplift 是负的，你会建议停掉吗？",
                 a="先看样本量和置信区间，负值可能只是随机波动。再看活动设计，比如利率有没有竞争力、目标人群对不对。必要时用更大的样本重新测试。"),
        ],
    ),
]

# ---------------------------------------------------------------- verify
con = sqlite3.connect(":memory:")
con.executescript(SCHEMA)
for name, (cols, rows) in TABLES.items():
    con.executemany(f"INSERT INTO {name} VALUES ({','.join('?' * len(cols))})", rows)


def run(sql):
    cur = con.execute(sql)
    return [d[0] for d in cur.description], cur.fetchall()


results = {}
for q in QUESTIONS:
    cols, rows = run(q["answer"])
    assert cols == q["output"], (q["id"], cols)
    assert rows, q["id"]
    results[q["id"]] = rows
    print(f"\nQ{q['id']} {q['title']}  ({len(rows)} rows)")
    for r in rows[:8]:
        print("   ", r)

# the story each question tells
uplift = {r[0]: r[3] for r in results[5]}
assert uplift["CMP05"] < 0 < min(v for k, v in uplift.items() if k != "CMP05"), uplift
assert len(set(uplift.values())) == len(uplift), uplift
rates6 = [r[3] for r in results[6]]
assert len(set(rates6)) == len(rates6) and results[6][0][0] == "21-29", results[6]
g9 = {r[0]: r for r in results[9]}
assert g9["test"][4] > g9["control"][4], g9
assert results[8][-1][0] == "ORGANIC" and any(r[0] == "CMP06" for r in results[8])
assert results[10][-1][4] is None and all(r[4] is not None for r in results[10][:-1])
assert any(r[5] == 14 for r in run("""WITH s AS (SELECT customer_id, contact_date,
    LAG(contact_date) OVER (PARTITION BY customer_id ORDER BY contact_date) AS p
    FROM campaign_targets WHERE group_flag='test')
    SELECT customer_id, 0,0,0,0, CAST(julianday(contact_date)-julianday(p) AS INTEGER) FROM s WHERE p IS NOT NULL""")[1])

# the traps really change the answer
traps = {
    2: QUESTIONS[1]["answer"].replace("AND a.status = 'approved'\n", ""),
    3: QUESTIONS[2]["answer"].replace("COUNT(DISTINCT CASE WHEN e.event_type = 'opened'    THEN e.customer_id END) AS opened",
                                      "COUNT(CASE WHEN e.event_type = 'opened' THEN 1 END) AS opened"),
    4: QUESTIONS[3]["answer"].replace("WHERE t.campaign_id = 'CMP01'",
                                      "WHERE t.campaign_id = 'CMP01' AND a.status = 'approved'"),
    7: QUESTIONS[6]["answer"].replace("< 14", "<= 14"),
    9: QUESTIONS[8]["answer"].replace("THEN x.amount END), 0) AS spend_before", "THEN x.amount END), NULL) AS spend_before"),
}
for qid, sql in traps.items():
    assert sql != QUESTIONS[qid - 1]["answer"], qid
    assert run(sql)[1] != results[qid], f"trap for Q{qid} gives the same answer"
print("\nAll answers verified; traps change the result.")

# ---------------------------------------------------------------- write data.json and the page
lines = ["{"]
names = list(TABLES)
for i, name in enumerate(names):
    cols, rows = TABLES[name]
    lines.append(f'"{name}": {{"columns": {json.dumps(cols)}, "rows": [')
    lines.append(",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows))
    lines.append("]}" + ("," if i < len(names) - 1 else ""))
lines.append("}")
(HERE / "data.json").write_text("\n".join(lines) + "\n", encoding="utf-8")

docs = [dict(name=n, desc=desc, rows=len(TABLES[n][1]), columns=cols) for n, desc, cols in DOCS]
page = (HERE / "page.template.html").read_text(encoding="utf-8")
page = (page.replace("__QUESTIONS__", json.dumps(QUESTIONS, ensure_ascii=False, indent=1))
            .replace("__TABLES__", json.dumps(docs, ensure_ascii=False))
            .replace("__SCHEMA__", json.dumps(SCHEMA)))
assert "</script" not in json.dumps(QUESTIONS, ensure_ascii=False)
(HERE / "campaign-sql-drills.html").write_text(page, encoding="utf-8")
print("rows:", {n: len(TABLES[n][1]) for n in names})
print("data.json", (HERE / "data.json").stat().st_size, "bytes; page", len(page.encode()), "bytes")
