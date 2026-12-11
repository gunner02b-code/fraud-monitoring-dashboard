-- t01  Build the transaction fraud rules.
-- One row per debit transaction with a 0/1 column per rule.
-- Like project 1, every rule looks only at what happened BEFORE the transaction.

DROP TABLE IF EXISTS p2p_context;
CREATE TABLE p2p_context AS
SELECT
    t.txn_id,
    -- first time this account has ever paid this person?
    CASE WHEN EXISTS (
        SELECT 1 FROM transactions p
        WHERE p.account_id = t.account_id AND p.counterparty = t.counterparty
          AND p.channel = 'p2p' AND p.ts < t.ts
    ) THEN 0 ELSE 1 END AS new_payee,
    -- most recent password reset in the 48 hours before this transfer
    (SELECT MAX(e.ts) FROM account_events e
      WHERE e.account_id = t.account_id AND e.event_type = 'password_reset'
        AND e.ts <= t.ts AND e.ts >= datetime(t.ts, '-48 hours')) AS recent_reset_ts
FROM transactions t
WHERE t.channel = 'p2p';

DROP TABLE IF EXISTS reset_context;
CREATE TABLE reset_context AS
SELECT
    e.account_id, e.ts AS reset_ts, e.ip_state AS reset_ip_state,
    -- was the reset done on a device this account had never used in the last 90 days?
    CASE WHEN EXISTS (
        SELECT 1 FROM account_events x
        WHERE x.account_id = e.account_id AND x.device_id = e.device_id
          AND x.ts < e.ts AND x.ts >= datetime(e.ts, '-90 days')
    ) THEN 0 ELSE 1 END AS reset_on_new_device,
    CASE WHEN e.ip_state <> a.home_state THEN 1 ELSE 0 END AS reset_out_of_state
FROM account_events e
JOIN accounts a USING (account_id)
WHERE e.event_type = 'password_reset';

-- Tiny card charges: how many different cards hit the same merchant in the same 30 minutes
DROP TABLE IF EXISTS small_card_bursts;
CREATE TABLE small_card_bursts AS
SELECT counterparty,
       strftime('%Y-%m-%d %H:', ts) || CASE WHEN CAST(strftime('%M', ts) AS INTEGER) < 30 THEN '00' ELSE '30' END AS half_hour,
       COUNT(DISTINCT account_id) AS cards
FROM transactions
WHERE channel = 'card' AND amount < 5
GROUP BY 1, 2;

DROP TABLE IF EXISTS txn_flags;
CREATE TABLE txn_flags AS
SELECT
    t.txn_id, t.account_id, t.ts, substr(t.ts, 1, 7) AS month, t.channel, t.amount,
    -- T1 account takeover: big transfer to a new payee within 48h of a password reset on a new device
    CASE WHEN t.channel = 'p2p' AND c.new_payee = 1 AND t.amount >= 250
          AND r.reset_on_new_device = 1 THEN 1 ELSE 0 END                 AS t1_reset_then_new_payee,
    -- T2 card testing: 10+ different cards with tiny charges at one merchant in 30 minutes
    CASE WHEN t.channel = 'card' AND t.amount < 5 AND b.cards >= 10 THEN 1 ELSE 0 END AS t2_card_testing,
    -- T3 big transfer to a new payee from another state's internet connection
    CASE WHEN t.channel = 'p2p' AND c.new_payee = 1 AND t.amount >= 250
          AND t.ip_state <> a.home_state THEN 1 ELSE 0 END                AS t3_new_payee_out_of_state,
    -- T4 any password reset in the last 48h followed by a transfer of $250+
    CASE WHEN t.channel = 'p2p' AND c.recent_reset_ts IS NOT NULL
          AND t.amount >= 250 THEN 1 ELSE 0 END                           AS t4_reset_then_big_transfer,
    CASE WHEN l.txn_id IS NOT NULL THEN 1 ELSE 0 END                      AS is_fraud,
    COALESCE(l.fraud_type, '')                                            AS fraud_type
FROM transactions t
JOIN accounts a USING (account_id)
LEFT JOIN p2p_context c ON c.txn_id = t.txn_id
LEFT JOIN reset_context r ON r.account_id = t.account_id AND r.reset_ts = c.recent_reset_ts
LEFT JOIN small_card_bursts b
       ON b.counterparty = t.counterparty
      AND b.half_hour = strftime('%Y-%m-%d %H:', t.ts) || CASE WHEN CAST(strftime('%M', t.ts) AS INTEGER) < 30 THEN '00' ELSE '30' END
LEFT JOIN transaction_labels l ON l.txn_id = t.txn_id
WHERE t.direction = 'debit';

SELECT COUNT(*) AS debits_scored, SUM(is_fraud) AS confirmed_fraud FROM txn_flags;
