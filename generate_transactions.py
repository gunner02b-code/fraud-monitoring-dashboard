"""
Generate fake account activity for a digital bank: logins, password resets,
card purchases, P2P transfers and payroll deposits, June to November 2026.

This adds the other half of fintech fraud work: fraud on accounts that are
already open (project 1 was fraud at the application).

What gets planted:
  - 2,500 ordinary customers. Some get new phones and reset their passwords,
    which looks a lot like an account takeover.
  - Account takeover (ATO): a fraudster resets the password from a new device
    in another state, then sends P2P money to brand-new payees. It ramps up
    in October and November.
  - Card testing: bursts of tiny charges at one merchant across many cards in
    a few minutes, to check which stolen card numbers work.

Outputs (in ./data): accounts.csv, account_events.csv, transactions.csv,
transaction_labels.csv. All names and numbers are made up.
"""
import csv
import datetime as dt
import os
import random

random.seed(2026)

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
START = dt.datetime(2026, 6, 1)
END = dt.datetime(2026, 11, 30, 23, 59)
N_ACCOUNTS = 2500
STATES = ["WI", "IL", "TX", "FL", "GA", "CA", "NY", "AZ", "MI", "OH"]
MERCHANTS = ["Grocery Mart", "Fuel Stop", "Coffee Hub", "Big Box Store", "Pharmacy Plus",
             "Streaming Co", "Ride Share", "Food Delivery", "Hardware Depot", "Online Market",
             "Pet Supply", "Fast Burger", "Gym Monthly", "Phone Carrier", "Book Nook"]

events, txns, labels = [], [], []
counter = {"txn": 0, "dev": 0, "payee": 0}


def rand_ts(start, end):
    return start + dt.timedelta(seconds=random.randint(0, int((end - start).total_seconds())))


def new_device():
    counter["dev"] += 1
    return f"d{counter['dev']:06d}"


def new_payee():
    counter["payee"] += 1
    return f"payee_{counter['payee']:06d}"


def add_txn(acct, ts, channel, direction, amount, counterparty, device, ip_state, fraud=None):
    counter["txn"] += 1
    tid = counter["txn"]
    txns.append({"txn_id": tid, "account_id": acct, "ts": ts.isoformat(sep=" "), "channel": channel,
                 "direction": direction, "amount": round(amount, 2), "counterparty": counterparty,
                 "device_id": device, "ip_state": ip_state})
    if fraud:
        ftype, source, lag_days = fraud
        labels.append({"txn_id": tid, "fraud_type": ftype, "label_source": source,
                       "label_date": min(END, ts + dt.timedelta(days=lag_days)).date().isoformat()})
    return tid


def main():
    os.makedirs(DATA, exist_ok=True)
    accounts = []
    for i in range(1, N_ACCOUNTS + 1):
        acct = f"A{i:05d}"
        state = random.choice(STATES)
        devices = [new_device() for _ in range(random.choice([1, 1, 2]))]
        payees = [new_payee() for _ in range(random.randint(2, 8))]
        opened = START - dt.timedelta(days=random.randint(60, 2000))
        accounts.append({"account_id": acct, "home_state": state, "opened_date": opened.date().isoformat(),
                         "_devices": devices, "_payees": payees})

        # payroll every two weeks
        pay = random.randint(900, 3200)
        day = START + dt.timedelta(days=random.randint(0, 13), hours=6)
        while day <= END:
            add_txn(acct, day, "ach", "credit", pay * random.uniform(0.97, 1.03), "Employer Payroll", "", "")
            day += dt.timedelta(days=14)

        # logins, card spending, P2P to friends and family, bills
        rent = random.randint(700, 2400)
        month = START
        while month <= END:
            m_end = min(END, (month.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(minutes=1))
            for _ in range(random.randint(2, 8)):
                events.append({"account_id": acct, "ts": rand_ts(month, m_end).isoformat(sep=" "),
                               "event_type": "login", "device_id": random.choice(devices), "ip_state": state})
            for _ in range(random.randint(10, 35)):
                ts = rand_ts(month, m_end)
                ip = state if random.random() < 0.95 else random.choice(STATES)   # travel
                add_txn(acct, ts, "card", "debit", random.lognormvariate(3.7, 0.9), random.choice(MERCHANTS),
                        random.choice(devices), ip)
            for _ in range(random.randint(0, 6)):
                ts = rand_ts(month, m_end)
                payee = random.choice(payees)
                if random.random() < 0.12:         # sometimes a genuinely new payee
                    payee = new_payee()
                    payees.append(payee)
                ip = state if random.random() < 0.95 else random.choice(STATES)   # paying a friend while traveling
                add_txn(acct, ts, "p2p", "debit", random.lognormvariate(4.3, 0.8), payee,
                        random.choice(devices), ip)
            # an honest password reset, sometimes because of a brand-new phone
            if random.random() < 0.03:
                ts = rand_ts(month, m_end)
                dev = new_device() if random.random() < 0.5 else random.choice(devices)
                if dev not in devices:
                    devices.append(dev)
                events.append({"account_id": acct, "ts": ts.isoformat(sep=" "), "event_type": "password_reset",
                               "device_id": dev, "ip_state": state})
                # and then they often pay someone new soon after, just like a takeover would
                if random.random() < 0.4:
                    p = new_payee()
                    payees.append(p)
                    ip = state if random.random() < 0.8 else random.choice(STATES)
                    add_txn(acct, ts + dt.timedelta(hours=random.randint(2, 40)), "p2p", "debit",
                            random.lognormvariate(5.6, 0.6), p, dev, ip)
            # rent or mortgage, and a couple of bills, by ACH
            add_txn(acct, month + dt.timedelta(days=random.randint(0, 4), hours=9), "ach", "debit",
                    rent, "Rent or Mortgage", "", "")
            for biller in random.sample(["Electric Co", "Water Utility", "Insurance Co", "Internet Co"], 2):
                add_txn(acct, rand_ts(month, m_end), "ach", "debit", random.uniform(60, 260), biller, "", "")
            month = m_end + dt.timedelta(minutes=1)

    # ---- account takeover: rising in the fall ----
    ato_per_month = {6: 6, 7: 7, 8: 6, 9: 8, 10: 16, 11: 27}
    for mth, n in ato_per_month.items():
        m_start = dt.datetime(2026, mth, 1)
        m_end = (m_start.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(minutes=1)
        for a in random.sample(accounts, n):
            ts = rand_ts(m_start, m_end - dt.timedelta(days=2))
            # most takeovers come from a new device in another state, but not all:
            # malware or a SIM swap can use the victim's own device, and a VPN can fake the state
            dev = new_device() if random.random() < 0.8 else random.choice(a["_devices"])
            ip = random.choice([s for s in STATES if s != a["home_state"]]) if random.random() < 0.75 else a["home_state"]
            events.append({"account_id": a["account_id"], "ts": ts.isoformat(sep=" "),
                           "event_type": "password_reset", "device_id": dev, "ip_state": ip})
            t = ts
            for _ in range(random.randint(1, 4)):
                t += dt.timedelta(minutes=random.randint(10, 600))
                amt = random.uniform(300, 2500) if random.random() < 0.85 else random.uniform(120, 249)
                add_txn(a["account_id"], t, "p2p", "debit", amt, new_payee(), dev, ip,
                        fraud=("account_takeover", "customer_dispute", random.randint(2, 20)))

    # ---- card testing bursts ----
    for b in range(14):
        ts0 = rand_ts(START, END)
        merchant = f"Web Merchant {random.randint(100, 999)}"
        for a in random.sample(accounts, random.randint(15, 45)):
            t = ts0 + dt.timedelta(seconds=random.randint(0, 900))
            add_txn(a["account_id"], t, "card", "debit", random.uniform(0.5, 4.99), merchant, "", "",
                    fraud=("card_testing", "network_alert", random.randint(1, 5)))

    txns.sort(key=lambda r: r["ts"])
    events.sort(key=lambda r: r["ts"])

    def write(name, rows, cols):
        with open(os.path.join(DATA, name), "w", newline="") as f:
            w = csv.DictWriter(f, cols)
            w.writeheader()
            w.writerows({c: r[c] for c in cols} for r in rows)

    write("accounts.csv", accounts, ["account_id", "home_state", "opened_date"])
    write("account_events.csv", events, ["account_id", "ts", "event_type", "device_id", "ip_state"])
    write("transactions.csv", txns, ["txn_id", "account_id", "ts", "channel", "direction", "amount",
                                     "counterparty", "device_id", "ip_state"])
    write("transaction_labels.csv", labels, ["txn_id", "fraud_type", "label_source", "label_date"])
    print(f"Wrote {len(accounts):,} accounts, {len(events):,} events, {len(txns):,} transactions, "
          f"{len(labels):,} confirmed fraud transactions to {DATA}")


if __name__ == "__main__":
    main()
