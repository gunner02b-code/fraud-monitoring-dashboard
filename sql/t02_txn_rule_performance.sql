-- t02  How good is each transaction rule?
-- Recall is measured against the kind of fraud the rule is built for:
-- T1, T3 and T4 target account takeover; T2 targets card testing.
WITH long AS (
              SELECT 'T1 reset on new device, then new payee' AS rule, 'account_takeover' AS target, t1_reset_then_new_payee   AS hit, is_fraud, fraud_type, amount FROM txn_flags
    UNION ALL SELECT 'T2 card testing burst',                          'card_testing',             t2_card_testing,                is_fraud, fraud_type, amount FROM txn_flags
    UNION ALL SELECT 'T3 new payee from another state',                'account_takeover',         t3_new_payee_out_of_state,      is_fraud, fraud_type, amount FROM txn_flags
    UNION ALL SELECT 'T4 any reset, then big transfer',                'account_takeover',         t4_reset_then_big_transfer,     is_fraud, fraud_type, amount FROM txn_flags
)
SELECT rule,
       SUM(hit)                                                         AS flagged,
       SUM(hit * is_fraud)                                              AS fraud_caught,
       SUM(hit * (1 - is_fraud))                                        AS good_flagged,
       ROUND(100.0 * SUM(hit * is_fraud) / NULLIF(SUM(hit), 0), 1)      AS precision_pct,
       ROUND(100.0 * SUM(CASE WHEN hit = 1 AND fraud_type = target THEN 1 ELSE 0 END)
             / SUM(CASE WHEN fraud_type = target THEN 1 ELSE 0 END), 1) AS recall_pct,
       ROUND(SUM(hit * is_fraud * amount), 0)                           AS fraud_dollars_caught
FROM long
GROUP BY rule, target
ORDER BY rule;
