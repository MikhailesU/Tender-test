-- Конкурентность лотов за последние 30 дней:
-- число ставок и отношение минимальной ставки к НМЦК.

SELECT
    l.id AS lot_id,
    t.number AS tender_number,
    l.name AS lot_name,
    l.nmck,
    COUNT(b.id) AS bids_count,
    MIN(b.amount) AS min_bid,
    CASE
        WHEN l.nmck > 0 THEN ROUND(MIN(b.amount) / l.nmck, 4)
        ELSE NULL
    END AS min_bid_to_nmck
FROM lots l
JOIN tenders t ON t.id = l.tender_id
LEFT JOIN bids b ON b.lot_id = l.id
WHERE COALESCE(t.published_at, t.created_at) >= now() - interval '30 days'
GROUP BY l.id, t.number, l.name, l.nmck
HAVING COUNT(b.id) > 0
ORDER BY bids_count DESC, min_bid_to_nmck ASC
LIMIT 10;
