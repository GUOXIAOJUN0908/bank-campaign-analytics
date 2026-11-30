-- CMP04 (usage campaign): each targeted cardholder's spend in the 30 days before and the 30 days from
-- the contact date. Customers with no transactions count as zero, not NULL.
SELECT t.customer_id,
       t.group_flag,
       COALESCE(SUM(CASE WHEN x.txn_date >= date(t.contact_date, '-30 days') AND x.txn_date < t.contact_date
                         THEN x.amount END), 0) AS spend_before,
       COALESCE(SUM(CASE WHEN x.txn_date >= t.contact_date AND x.txn_date < date(t.contact_date, '+30 days')
                         THEN x.amount END), 0) AS spend_after,
       COALESCE(SUM(CASE WHEN x.category = 'Dining'
                          AND x.txn_date >= date(t.contact_date, '-30 days') AND x.txn_date < t.contact_date
                         THEN x.amount END), 0) AS dining_before,
       COALESCE(SUM(CASE WHEN x.category = 'Dining'
                          AND x.txn_date >= t.contact_date AND x.txn_date < date(t.contact_date, '+30 days')
                         THEN x.amount END), 0) AS dining_after
FROM campaign_targets t
LEFT JOIN card_transactions x ON x.customer_id = t.customer_id
WHERE t.campaign_id = 'CMP04'
GROUP BY t.customer_id, t.group_flag;
