-- One row per targeted customer of each acquisition campaign, test and control alike.
-- converted = 1 if the customer had an APPROVED application for the campaign's own product
-- between the contact date and 30 days after it (control customers have a reference contact date).
SELECT t.campaign_id,
       t.group_flag,
       t.customer_id,
       cu.age,
       cu.segment,
       MAX(CASE WHEN a.app_id IS NOT NULL THEN 1 ELSE 0 END) AS converted
FROM campaign_targets t
JOIN campaigns c  ON c.campaign_id  = t.campaign_id
JOIN customers cu ON cu.customer_id = t.customer_id
LEFT JOIN applications a
       ON a.customer_id = t.customer_id
      AND a.product     = c.product
      AND a.status      = 'approved'
      AND a.apply_date BETWEEN t.contact_date AND date(t.contact_date, '+30 days')
WHERE c.objective = 'acquisition'
GROUP BY t.campaign_id, t.group_flag, t.customer_id, cu.age, cu.segment;
