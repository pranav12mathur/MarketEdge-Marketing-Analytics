-- Standalone analytical query for the generated SQLite database.
-- Rank campaigns within their marketing channel by contact conversion rate.
-- Aggregating each fact separately avoids duplicating campaign spend when joining.

WITH contact_metrics AS (
    SELECT Campaign_ID,
           SUM(Delivered) AS delivered,
           SUM(Converted) AS conversions,
           COUNT(DISTINCT CASE WHEN Converted = 1 THEN Customer_ID END)
               AS unique_converted_customers
    FROM ContactEvents
    GROUP BY Campaign_ID
), purchase_metrics AS (
    SELECT e.Campaign_ID, SUM(p.Revenue) AS revenue
    FROM Purchases p
    JOIN ContactEvents e ON e.Contact_ID = p.Contact_ID
    WHERE p.Purchase_Status = 'Completed'
    GROUP BY e.Campaign_ID
), campaign_metrics AS (
    SELECT c.Campaign_ID, c.Campaign_Name, h.Channel_Used,
           c.Campaign_Spend,
           COALESCE(m.delivered, 0) AS delivered,
           COALESCE(m.conversions, 0) AS conversions,
           COALESCE(m.unique_converted_customers, 0) AS unique_converted_customers,
           COALESCE(p.revenue, 0) AS revenue,
           1.0 * m.conversions / NULLIF(m.delivered, 0) AS conversion_rate,
           c.Campaign_Spend / NULLIF(m.conversions, 0) AS cost_per_conversion,
           (COALESCE(p.revenue, 0) - c.Campaign_Spend)
               / NULLIF(c.Campaign_Spend, 0) AS roi
    FROM Campaigns c
    JOIN Channels h ON h.Channel_ID = c.Channel_ID
    LEFT JOIN contact_metrics m ON m.Campaign_ID = c.Campaign_ID
    LEFT JOIN purchase_metrics p ON p.Campaign_ID = c.Campaign_ID
)
SELECT *,
       DENSE_RANK() OVER (
           PARTITION BY Channel_Used ORDER BY conversion_rate DESC
       ) AS channel_conversion_rank
FROM campaign_metrics
ORDER BY Channel_Used, channel_conversion_rank, Campaign_ID;
