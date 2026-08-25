-- Топ-3 компании по сумме выигранных тендеров за последние 30 дней.
-- Победитель — contractor, связанный с company; сумма = SUM(lots.nmck) по выигранным тендерам.

SELECT
    c.id,
    c.name,
    c.inn,
    COUNT(DISTINCT t.id) AS won_tenders,
    COALESCE(SUM(l.nmck), 0) AS won_amount
FROM tenders t
JOIN contractors ct ON ct.id = t.winner_contractor_id
JOIN companies c ON c.id = ct.company_id
JOIN lots l ON l.tender_id = t.id
WHERE t.status = 'won'
  AND t.updated_at >= now() - interval '30 days'
GROUP BY c.id, c.name, c.inn
ORDER BY won_amount DESC, won_tenders DESC
LIMIT 3;
