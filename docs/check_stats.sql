-- Контрольные итоги для SQLite (demo.sqlite3). Запрос только читает данные.
-- Время сеансов в базе хранится в UTC. Для всех будущих дат оставьте NULL.
-- Для ограниченного периода замените NULL на 7 или 30.
WITH params AS (SELECT NULL AS days),
future AS (
    SELECT s.session_id, e.event_id, c.name AS category
    FROM event_sessions AS s
    JOIN events AS e ON e.event_id = s.event_id
    JOIN event_categories AS c ON c.category_id = e.category_id
    CROSS JOIN params p
    WHERE e.status = 'published'
      AND julianday(e.publish) <= julianday('now')
      AND julianday(s.starts_at) > julianday('now')
      AND (p.days IS NULL OR julianday(s.starts_at) <= julianday('now') + p.days)
),
totals AS (
    SELECT f.category AS category,
           COUNT(DISTINCT f.event_id) AS events,
           COUNT(DISTINCT f.session_id) AS sessions,
           COUNT(CASE WHEN i.status IN ('issued', 'used') THEN i.item_id END) AS tickets
    FROM future f
    LEFT JOIN tickets t ON t.session_id = f.session_id
    LEFT JOIN order_items i ON i.ticket_id = t.ticket_id
    GROUP BY f.category
)
SELECT category, events, sessions, tickets,
       ROUND(100.0 * tickets / NULLIF(SUM(tickets) OVER (), 0), 1) AS share_percent
FROM totals ORDER BY tickets DESC, category;
