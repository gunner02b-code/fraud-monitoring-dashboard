# Fraud monitoring dashboard (SQL + Python)

Fraud teams don't just catch fraud. They also watch their rules every month, so they notice when a
new attack starts or a rule stops working. This project builds that monitoring for both halves of
fintech fraud:

- **Account activity:** 2,500 fake digital bank accounts with 460,000 transactions from June to
  November 2026. Account takeover and card testing are planted in it.
- **Applications:** the loan applications from my
  [synthetic identity project](https://github.com/gunner02b-code/synthetic-identity-fraud-detection).

Everything ends up in `dashboard.html`, one file that opens in any browser on a computer or a phone.

**The headline:** fraud losses, driven by account takeover, rose from about 23 basis points of debit
volume (June to September) to 86 in November. The drift check flagged all three takeover rules in
November at 2 to 2.6 times their usual volume, and the dashboard puts that at the top under
"Needs attention".

**Skills shown:** SQL window functions, fraud loss in basis points, per-rule precision and recall,
rule drift alerts, account takeover and card testing patterns, a dashboard in plain Python.

## How to run it

Needs Python 3 and the [synthetic identity project](https://github.com/gunner02b-code/synthetic-identity-fraud-detection)
cloned next to this one (it builds that project's database automatically if needed).

```bash
git clone https://github.com/gunner02b-code/synthetic-identity-fraud-detection.git
git clone https://github.com/gunner02b-code/fraud-monitoring-dashboard.git
cd fraud-monitoring-dashboard
python3 generate_transactions.py   # makes the fake account data in ./data (about 10 seconds)
python3 build_dashboard.py         # runs the SQL and writes dashboard.html (about 30 seconds)
```

This repo leaves out the generated data and database (about 130 MB); those two commands rebuild them.
The finished `dashboard.html` is included, so you can download and open it without running anything.

Then open `dashboard.html`. To explore the data yourself, open `monitoring.db` in the free
DB Browser for SQLite.

## What's in here

| File | What it does |
|---|---|
| `generate_transactions.py` | Makes accounts, logins, password resets, card purchases, P2P transfers, payroll and bills, with fraud planted |
| `sql/t01_build_txn_flags.sql` | Four transaction rules, each using only what happened before the transaction |
| `sql/t02_txn_rule_performance.sql` | Precision and recall for each rule |
| `sql/t03_monthly_txn_trend.sql` | Fraud losses by month, in basis points |
| `sql/t04_rule_drift.sql` | Compares each rule's monthly volume with its 3-month average, using window functions |
| `load_data.py` | Loads the CSVs into SQLite and runs the SQL files |
| `build_dashboard.py` | Builds the dashboard page, with charts drawn in plain SVG (no libraries) |
| `dashboard.html` | The finished dashboard |

## The fraud in the data

- **Account takeover (ATO):** someone gets into a real customer's account, resets the password and
  sends money by P2P to people the customer has never paid. Most come from a new device in another
  state, but some use the victim's own device (malware or a SIM swap) or a VPN in the right state.
  It ramps up in October and November.
- **Card testing:** a burst of tiny charges at one website across many cards in a few minutes, to
  find out which stolen card numbers work before using them for real.
- **The honest look-alikes:** about 3% of customers a month reset their password, often because of
  a new phone, and some pay someone new right after. People also pay friends while traveling.

## The rules

| Rule | Logic | Precision | Recall |
|---|---|---|---|
| T1 | Transfer of $250+ to a new payee within 48 hours of a password reset on a never-seen device | 77.5% | 72.1% |
| T2 | 10+ different cards with charges under $5 at one merchant in 30 minutes | 100% | 97.7% |
| T3 | Transfer of $250+ to a new payee from an internet connection in another state | 60.7% | 64.5% |
| T4 | Any password reset in the last 48 hours, then a transfer of $250+ | 61.3% | 88.4% |

Recall is measured against the fraud each rule targets (takeover for T1, T3, T4; card testing for T2).

## What I found

1. **Fraud losses nearly quadrupled** from about 23 basis points of debit volume (June to
   September) to 86 in November, almost all from account takeover.
2. **The drift check flagged it in November,** with all three takeover rules at 2 to 2.6 times
   their 3-month average. In October T1 and T4 were already at 1.9 to 2.0 times, just under the
   2x alert line. A 1.5x line would have warned a month sooner, at the cost of more false alarms.
   Picking that line is a real tuning decision.
3. **Rules work best layered.** T1 is the most precise; T4 catches the most. Takeovers from the
   victim's own device slip past T1, and VPNs slip past T3. Used together the three rules flag 304
   transfers and catch 152 of the 172 takeover transfers.
4. **Honest password resets are the main false alarm.** A customer with a new phone looks just
   like a takeover for the first day. Adding a step-up check (a text code or a call) beats
   blocking them.
5. **Card testing is easy to catch but cheap per charge** ($1,183 in tiny charges). Its real cost
   comes later, when the working cards are used, so it's worth catching anyway.

The data is fake and cleaner than real data, so real precision and recall would be lower. The
method carries over: point-in-time rules, precision and recall per rule, losses in basis points,
and a monthly drift alert.

## A note on data

All accounts, transactions and merchants are made up by `generate_transactions.py`.
