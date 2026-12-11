"""Load the transaction CSVs into monitoring.db and run the SQL files in ./sql."""
import csv
import os
import sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
SQL = os.path.join(HERE, "sql")
DB = os.path.join(HERE, "monitoring.db")

NUMERIC = {"txn_id", "amount"}


def load(conn, table, filename):
    with open(os.path.join(DATA, filename), newline="") as f:
        reader = csv.DictReader(f)
        cols = reader.fieldnames
        conn.execute(f"DROP TABLE IF EXISTS {table}")
        conn.execute(f"CREATE TABLE {table} (" + ", ".join(
            f"{c} {'INTEGER' if c == 'txn_id' else 'REAL' if c == 'amount' else 'TEXT'}" for c in cols) + ")")
        conn.executemany(f"INSERT INTO {table} VALUES ({','.join('?' * len(cols))})",
                         ([float(r[c]) if c == "amount" else int(r[c]) if c == "txn_id" else r[c]
                           for c in cols] for r in reader))


def run_sql_file(conn, path):
    """Run every statement; return (headers, rows) of the last SELECT."""
    result, stmt = None, ""
    with open(path) as f:
        for line in f:
            stmt += line
            if sqlite3.complete_statement(stmt):
                cur = conn.execute(stmt)
                if cur.description:
                    result = ([d[0] for d in cur.description], cur.fetchall())
                stmt = ""
    conn.commit()
    return result


def build():
    if not os.path.exists(os.path.join(DATA, "transactions.csv")):
        raise SystemExit("No data yet. Run:  python3 generate_transactions.py")
    if os.path.exists(DB):
        os.remove(DB)
    conn = sqlite3.connect(DB)
    load(conn, "accounts", "accounts.csv")
    load(conn, "account_events", "account_events.csv")
    load(conn, "transactions", "transactions.csv")
    load(conn, "transaction_labels", "transaction_labels.csv")
    conn.executescript("""
        CREATE INDEX ix_t_acct_cp ON transactions (account_id, counterparty, ts);
        CREATE INDEX ix_e_acct ON account_events (account_id, event_type, ts);
        CREATE INDEX ix_e_dev ON account_events (account_id, device_id, ts);
        CREATE INDEX ix_l ON transaction_labels (txn_id);
    """)
    conn.commit()
    results = {}
    for name in sorted(os.listdir(SQL)):
        if name.endswith(".sql"):
            results[name] = run_sql_file(conn, os.path.join(SQL, name))
    return conn, results


if __name__ == "__main__":
    _, res = build()
    for name, (h, rows) in res.items():
        print(f"\n== {name}\n{h}")
        for r in rows:
            print(r)
