USE evaluation_system;

INSERT IGNORE INTO cycle_targets (cycle_id, target_id)
SELECT ec.id, t.id
FROM eval_cycles ec
CROSS JOIN targets t
JOIN offices o ON o.id = t.office_id
LEFT JOIN campuses c ON c.id = t.campus_id
WHERE t.target_type = 'office'
  AND t.active = 1
  AND (t.campus_id IS NULL OR c.active = 1)
  AND (ec.status = 'draft' OR (ec.status = 'open' AND ec.closes_at > UTC_TIMESTAMP()));
