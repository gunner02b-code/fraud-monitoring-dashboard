-- t03  Fraud losses by month, in basis points of debit volume.
-- 1 basis point = 0.01%. Fintech fraud teams usually report losses this way.
SELECT
    month,
    COUNT(*)                                                         AS debits,
    ROUND(SUM(amount), 0)                                            AS debit_dollars,
    SUM(is_fraud)                                                    AS fraud_txns,
    ROUND(SUM(is_fraud * amount), 0)                                 AS fraud_dollars,
    ROUND(10000.0 * SUM(is_fraud * amount) / SUM(amount), 1)         AS fraud_bps,
    SUM(CASE WHEN fraud_type = 'account_takeover' THEN 1 ELSE 0 END) AS ato_txns,
    SUM(CASE WHEN fraud_type = 'card_testing' THEN 1 ELSE 0 END)     AS card_testing_txns,
    SUM(t1_reset_then_new_payee)                                     AS t1_alerts
FROM txn_flags
GROUP BY month
ORDER BY month;
