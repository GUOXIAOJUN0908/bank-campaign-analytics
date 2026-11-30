# Bank Campaign Analytics

Did the bank's marketing campaigns actually work? This project measures six campaigns at a simulated retail bank against randomised control groups. It covers:

- incremental conversions and what each one cost,
- how badly last-touch attribution misleads,
- who responds,
- how big a test needs to be.

The data work is done in SQL and the statistics and report in Python. The project also includes 10 interactive SQL drills on the same data.

**Report:** [`reports/campaign_report.md`](reports/campaign_report.md)
**SQL drills (live):** https://guoxiaojun0908.github.io/bank-campaign-analytics/

[![CI](https://github.com/GUOXIAOJUN0908/bank-campaign-analytics/actions/workflows/ci.yml/badge.svg)](https://github.com/GUOXIAOJUN0908/bank-campaign-analytics/actions/workflows/ci.yml)

## The business question

Between March and July 2026, a retail bank ran six campaigns by email, SMS and app push. They promoted a cashback credit card, a fixed deposit, travel insurance, a personal loan and card spending. The marketing dashboard reports clicks and last-touch attribution. The questions are:

1. Which campaigns **caused** extra applications, compared with customers who were held out?
2. What did each **extra** conversion cost?
3. Where does last-touch attribution get it wrong?
4. Which customers respond?
5. Are the tests big enough to answer these questions at all?

## Headline results

![Uplift by campaign](reports/figures/uplift_by_campaign.png)

| Campaign | Uplift in 30-day conversion (95% CI) | Cost per incremental conversion |
|---|--:|--:|
| CMP06 Cashback Card Reminder (SMS) | +10.5 pp (+7.3 to +13.3) | SGD 12.65 |
| CMP02 Fixed Deposit Promo (SMS) | +10.0 pp (+7.6 to +12.1) | SGD 21.43 |
| CMP03 Travel Insurance Bundle (app push) | +5.0 pp (+2.7 to +6.9) | SGD 33.33 |
| CMP01 Cashback Card Launch (email) | +10.2 pp (+8.3 to +11.9) | SGD 48.86 |
| CMP05 Personal Loan Low Rate (email) | **−2.5 pp** (−4.7 to −0.7) | none: it lowered conversion |

- **Last-touch attribution credits 1,469 conversions to these campaigns. The control groups show that about 879 were caused by them.** Last-touch over-credits the reminder CMP06, under-credits the launch email CMP01 that the reminder followed, and gives the harmful CMP05 credit for 91 conversions.
- **The cashback card works for younger customers:** the uplift is +20.2 pp for ages 21–29 and +1.8 pp for 50+. The apparent segment differences are mostly differences in age mix.
- **The dining campaign CMP04 added SGD 150 of card spend per cardholder in 30 days** (difference-in-differences), almost all of it on dining.
- **Small holdouts can't answer the question.** With control groups of 24–30 people, the same tests could only detect uplifts of 10–20 points.

The [full report](reports/campaign_report.md) covers the funnel, cost, attribution, targeting, contact frequency and test sizing, and gives six recommendations.

## Approach

1. **Simulate the bank** ([`campaign_data.py`](campaign_data.py)). The dataset has 8,000 customers, six campaigns with random 20% holdouts, and six months of events, applications and card transactions. The effects are **planted**, so the method can be checked against a known truth:
   - one campaign that hurts,
   - an age effect,
   - two campaigns that overlap.

   The data also includes the quirks of real campaign data: late conversions, duplicate applications, SMS with no open tracking, and cardholders with no spend.
2. **Query in SQL** ([`analysis/sql/`](analysis/sql)). Six queries produce:
   - a campaign summary,
   - a customer-level funnel,
   - conversions within a 30-day window,
   - last-touch attribution (`ROW_NUMBER`),
   - contact frequency (`LAG`),
   - card spend before and after contact.
3. **Add statistics** ([`analysis/stats.py`](analysis/stats.py)). The module uses only the standard library:
   - Newcombe's interval for a difference in rates, which stays reliable near 0%,
   - a two-proportion z-test,
   - minimum detectable effect and power,
   - a Welch difference-in-differences for spend.

   Each method is tested against published reference values.
4. **Write the report** ([`analysis/report.py`](analysis/report.py)). It produces tables, four figures and recommendations. Every number is filled in by code, and CI fails if the committed report differs from a fresh run.
5. **Validate** ([`tests/`](tests)). The tests check that:
   - the analysis recovers the planted rates and every planted uplift falls inside its interval,
   - the SQL agrees with an independent pandas calculation,
   - the scale-1 data is byte-for-byte the drills dataset.

## SQL drills

Ten interview-style exercises on the 320-customer version of the same data. They run entirely in the browser using [sql.js](https://sql.js.org).

| # | Level | Task | SQL techniques |
|---|---|---|---|
| 1 | 1 | Campaign overview: targeted, test and control sizes | JOIN, conditional aggregation |
| 2 | 1 | Target list: consented, aged 25–40, Affluent or Premier, no existing credit card | NOT EXISTS, filters |
| 3 | 1 | Email funnel: delivered → opened → clicked, with open and click rates | COUNT DISTINCT, integer division |
| 4 | 2 | 30-day conversion rate, test vs control | LEFT JOIN, date windows |
| 5 | 2 | Uplift for every acquisition campaign | CTEs, conditional averages |
| 6 | 2 | Conversion rate by age band | CASE bucketing, GROUP BY |
| 7 | 3 | Contact fatigue: repeat contacts within 14 days | LAG, date differences |
| 8 | 3 | Last-touch attribution of approved applications (or ORGANIC) | ROW_NUMBER, COALESCE |
| 9 | 3 | Card spend 30 days before vs after contact, test vs control | difference-in-differences, COALESCE |
| 10 | 3 | Cost per incremental conversion | multiple CTEs, NULL handling |

When you run a query, the page compares your result with the reference answer. It tells you whether the column count, row count or sort order is wrong, or which row and column differ.

[`build_drills.py`](build_drills.py) checks the drills before it writes anything:

- It runs every reference answer against the data.
- For five classic mistakes, such as counting repeat opens twice or treating no spend as NULL, it runs a **trap** version and confirms that the trap gives a different result.

## Run it

Requires Python 3.9 or later.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m analysis       # writes reports/campaign_report.md, results.json and figures/
pytest -q                # 25 tests
python build_drills.py   # drills page and data (standard library only)
```

The drills page loads `data.json`, so serve the folder over HTTP rather than opening the file directly:

```bash
python -m http.server 8000
```

Then open http://localhost:8000/drills/campaign-sql-drills.html.

## Project structure

```
campaign_data.py              simulated bank: generate(scale), planted truth, schema
analysis/
  sql/                        the six analysis queries
  stats.py                    intervals, z-test, MDE and power, difference in means
  metrics.py                  runs the SQL and adds the statistics (pandas)
  charts.py                   report figures (matplotlib)
  report.py                   whole pipeline: python -m analysis
reports/
  campaign_report.md          generated report (do not edit; edit report_template.md)
  report_template.md          narrative with placeholders for every number
  results.json                every metric, machine-readable
  figures/
build_drills.py               10 questions, reference answers, verification, page build
drills/                       page template, generated page and data.json
tests/                        stats, data invariants, analysis vs planted truth, SQL vs pandas
scripts/                      GitHub Pages assembly, page-script syntax check
.github/workflows/ci.yml      tests, rebuild, reproducibility check, deploy
```

## Dataset

| Table | Rows (drills, 320 customers) | Rows (analysis, 8,000 customers) | Contents |
|---|--:|--:|---|
| `customers` | 320 | 8,000 | Age, segment (Mass / Affluent / Premier), join date, marketing consent |
| `campaigns` | 6 | 6 | Product, objective (acquisition / usage), channel, launch date, cost |
| `campaign_targets` | 752 | 18,860 | Who was selected for each campaign; test or control group; contact date |
| `campaign_events` | 1,006 | 24,150 | Delivered / opened / clicked events (test groups only; SMS has no opens) |
| `applications` | 392 | 9,607 | Product applications in 2025–2026, approved or rejected |
| `card_transactions` | 3,622 | 91,265 | Card spend, April–July 2026, by category |

## Notes

- All customers, campaigns and figures are fictional. This project is not affiliated with any bank.
- The drills' briefs, hints and explanations are in Simplified Chinese. Each question also has a one-line English task. The report, code and SQL are in English.

## License

[MIT](LICENSE)
