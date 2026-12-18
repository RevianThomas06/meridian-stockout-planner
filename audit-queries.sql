.headers on
.mode column
-- Should yield zero foreign-key violations.
PRAGMA foreign_key_check;
-- Expected dates anti-join daily grain to show missing rows without rewriting them.
WITH RECURSIVE calendar(day) AS (
 SELECT '2026-04-06'
 UNION ALL SELECT date(day,'+1 day') FROM calendar WHERE day<'2026-11-01'
)
SELECT a.store_id, a.sku_id, COUNT(*) AS expected_days,
 SUM(d.day IS NULL) AS missing_days,
 COALESCE(SUM(d.censored),0) AS capped_days,
 SUM(CASE WHEN d.sold=0 AND d.available>0 THEN 1 ELSE 0 END) AS observed_zero_days
FROM assortment a CROSS JOIN calendar c
LEFT JOIN signal d ON d.store_id=a.store_id AND d.sku_id=a.sku_id AND d.day=c.day
GROUP BY a.store_id,a.sku_id ORDER BY a.store_id,a.sku_id;
-- Detect missing position snapshots before a planning run.
SELECT store_id,sku_id FROM planning_keys WHERE on_hand IS NULL;
