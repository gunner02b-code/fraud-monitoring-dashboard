-- t04  Drift check: is any rule firing far more (or less) than usual?
-- Compares each month with the average of the three months before it,
-- using window functions. A ratio of 2.0 means twice the usual volume.
WITH monthly AS (
              SELECT month, 'T1 reset on new device, then new payee' AS rule, SUM(t1_reset_then_new_payee) AS hits FROM txn_flags GROUP BY month
    UNION ALL SELECT month, 'T3 new payee from another state',      SUM(t3_new_payee_out_of_state)            FROM txn_flags GROUP BY month
    UNION ALL SELECT month, 'T4 any reset, then big transfer',      SUM(t4_reset_then_big_transfer)           FROM txn_flags GROUP BY month
),
with_baseline AS (
    SELECT month, rule, hits,
           AVG(hits) OVER (PARTITION BY rule ORDER BY month
                           ROWS BETWEEN 3 PRECEDING AND 1 PRECEDING) AS trailing_avg,
           COUNT(*)  OVER (PARTITION BY rule ORDER BY month
                           ROWS BETWEEN 3 PRECEDING AND 1 PRECEDING) AS months_of_history
    FROM monthly
)
SELECT month, rule, hits,
       ROUND(trailing_avg, 1)                         AS usual_hits,
       ROUND(hits / NULLIF(trailing_avg, 0), 2)       AS ratio_to_usual,
       CASE WHEN months_of_history < 3 THEN 'not enough history'
            WHEN hits >= 2 * trailing_avg THEN 'ALERT: unusually high'
            WHEN hits <= 0.5 * trailing_avg THEN 'ALERT: unusually low'
            ELSE 'normal' END                         AS status
FROM with_baseline
ORDER BY rule, month;
