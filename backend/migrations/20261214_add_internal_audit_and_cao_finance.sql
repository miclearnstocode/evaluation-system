START TRANSACTION;

INSERT INTO central_offices (office_name, office_head_name) VALUES
    ('Internal Audit', 'Mr. Federico Linan'),
    ('CAO Finance', 'Atty. Toche Vic Doce')
ON DUPLICATE KEY UPDATE office_head_name = VALUES(office_head_name);

INSERT INTO offices (code, title, evaluator_roles)
SELECT CONCAT('CENTRAL_OFFICE_', co.id), co.office_name,
       'teaching_faculty,non_teaching_staff,campus_administrator_satellite_director,director,vice_president'
FROM central_offices co
WHERE co.office_name IN ('Internal Audit', 'CAO Finance')
ON DUPLICATE KEY UPDATE title = VALUES(title);

INSERT INTO targets (target_type, office_id, campus_id, is_central, office_head_name)
SELECT 'office', o.id, 28, 1, co.office_head_name
FROM central_offices co
JOIN offices o ON o.code = CONCAT('CENTRAL_OFFICE_', co.id)
WHERE co.office_name IN ('Internal Audit', 'CAO Finance')
ON DUPLICATE KEY UPDATE office_head_name = VALUES(office_head_name),
                        campus_id = VALUES(campus_id), is_central = VALUES(is_central);

INSERT INTO cycle_targets (cycle_id, target_id)
SELECT ec.id, t.id
FROM eval_cycles ec
CROSS JOIN central_offices co
JOIN offices o ON o.code = CONCAT('CENTRAL_OFFICE_', co.id)
JOIN targets t ON t.target_type = 'office' AND t.office_id = o.id
WHERE co.office_name IN ('Internal Audit', 'CAO Finance')
  AND t.active = 1
  AND (ec.status = 'draft' OR (ec.status = 'open' AND ec.closes_at > UTC_TIMESTAMP()))
ON DUPLICATE KEY UPDATE target_id = VALUES(target_id);

COMMIT;
