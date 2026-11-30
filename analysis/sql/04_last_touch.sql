-- Last-touch attribution, the way many campaign dashboards report results: each customer with an
-- approved 2026 application is credited to the most recent test-group contact for the same product in
-- the 30 days before the application. Customers with no such contact are ORGANIC.
WITH contacts AS (
    SELECT t.campaign_id, t.customer_id, t.contact_date, c.product
    FROM campaign_targets t
    JOIN campaigns c ON c.campaign_id = t.campaign_id
    WHERE t.group_flag = 'test' AND c.objective = 'acquisition'
),
approved AS (
    SELECT app_id, customer_id, product, apply_date
    FROM applications
    WHERE status = 'approved' AND apply_date >= '2026-01-01'
),
ranked AS (
    SELECT a.app_id, a.customer_id, k.campaign_id,
           ROW_NUMBER() OVER (PARTITION BY a.app_id
                              ORDER BY k.contact_date DESC, k.campaign_id) AS rn
    FROM approved a
    JOIN contacts k
      ON k.customer_id = a.customer_id
     AND k.product     = a.product
     AND a.apply_date BETWEEN k.contact_date AND date(k.contact_date, '+30 days')
)
SELECT COALESCE(r.campaign_id, 'ORGANIC') AS credited_to,
       COUNT(DISTINCT a.customer_id)      AS customers,
       COUNT(*)                           AS applications
FROM approved a
LEFT JOIN ranked r ON r.app_id = a.app_id AND r.rn = 1
GROUP BY COALESCE(r.campaign_id, 'ORGANIC')
ORDER BY credited_to;
