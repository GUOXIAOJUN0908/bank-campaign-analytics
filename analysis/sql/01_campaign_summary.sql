-- One row per campaign: what it promoted, how, when, what it cost, and how big each group was.
SELECT c.campaign_id,
       c.campaign_name,
       c.product,
       c.objective,
       c.channel,
       c.launch_date,
       c.cost,
       COUNT(*)                                              AS targeted,
       SUM(CASE WHEN t.group_flag = 'test'    THEN 1 ELSE 0 END) AS test_size,
       SUM(CASE WHEN t.group_flag = 'control' THEN 1 ELSE 0 END) AS control_size
FROM campaigns c
JOIN campaign_targets t ON t.campaign_id = c.campaign_id
GROUP BY c.campaign_id, c.campaign_name, c.product, c.objective, c.channel, c.launch_date, c.cost
ORDER BY c.campaign_id;
