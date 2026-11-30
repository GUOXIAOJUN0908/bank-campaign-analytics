-- How often the bank actually messaged each customer in 2026 (test-group contacts only), and the
-- shortest gap between two messages to the same customer.
WITH contacts AS (
    SELECT customer_id, contact_date,
           LAG(contact_date) OVER (PARTITION BY customer_id ORDER BY contact_date, campaign_id) AS prev_date
    FROM campaign_targets
    WHERE group_flag = 'test'
)
SELECT customer_id,
       COUNT(*) AS messages,
       MIN(CAST(julianday(contact_date) - julianday(prev_date) AS INTEGER)) AS min_gap_days
FROM contacts
GROUP BY customer_id;
