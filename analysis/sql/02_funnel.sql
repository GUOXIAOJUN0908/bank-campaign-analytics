-- Engagement funnel for the test group of each campaign, counted in customers (a customer who opens
-- three times counts once). SMS has no open tracking, so its opened count is NULL.
SELECT t.campaign_id,
       c.channel,
       COUNT(DISTINCT t.customer_id)                                              AS test_size,
       COUNT(DISTINCT CASE WHEN e.event_type = 'delivered' THEN e.customer_id END) AS delivered,
       CASE WHEN c.channel = 'SMS' THEN NULL
            ELSE COUNT(DISTINCT CASE WHEN e.event_type = 'opened' THEN e.customer_id END) END AS opened,
       COUNT(DISTINCT CASE WHEN e.event_type = 'clicked'   THEN e.customer_id END) AS clicked
FROM campaign_targets t
JOIN campaigns c ON c.campaign_id = t.campaign_id
LEFT JOIN campaign_events e
       ON e.campaign_id = t.campaign_id
      AND e.customer_id = t.customer_id
WHERE t.group_flag = 'test'
GROUP BY t.campaign_id, c.channel
ORDER BY t.campaign_id;
