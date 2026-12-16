START TRANSACTION;

INSERT INTO central_offices (office_name, office_head_name)
VALUES
    ('Digitalization Office', 'Dr. Rosel L. Dionio'),
    ('Cash Unit', 'Ms. Fe D. Vergabera')
ON DUPLICATE KEY UPDATE
    office_head_name = VALUES(office_head_name);

INSERT INTO offices (code, title, evaluator_roles)
SELECT CONCAT('CENTRAL_OFFICE_', co.id), co.office_name,
       'teaching_faculty,non_teaching_staff,campus_administrator_satellite_director,director,vice_president'
FROM central_offices AS co
WHERE co.office_name IN ('Digitalization Office', 'Cash Unit')
ON DUPLICATE KEY UPDATE
    title = VALUES(title),
    evaluator_roles = VALUES(evaluator_roles);

INSERT INTO targets (target_type, office_id, campus_id, is_central, office_head_name)
SELECT 'office', o.id, 28, 1, co.office_head_name
FROM central_offices AS co
JOIN offices AS o ON o.code = CONCAT('CENTRAL_OFFICE_', co.id)
WHERE co.office_name IN ('Digitalization Office', 'Cash Unit')
ON DUPLICATE KEY UPDATE
    office_head_name = VALUES(office_head_name),
    campus_id = VALUES(campus_id),
    is_central = VALUES(is_central);

INSERT INTO evaluation_role_targets
    (evaluator_role, target_id, evaluator_scope, access_condition, exclude_assigned_target)
SELECT r.evaluator_role, t.id, r.evaluator_scope, 'any', r.exclude_assigned_target
FROM central_offices AS co
JOIN offices AS o ON o.code = CONCAT('CENTRAL_OFFICE_', co.id)
JOIN targets AS t ON t.office_id = o.id AND t.target_type = 'office'
CROSS JOIN (
    SELECT 'teaching_faculty' AS evaluator_role, 'campus' AS evaluator_scope,
           0 AS exclude_assigned_target
    UNION ALL SELECT 'non_teaching_staff', 'any', 0
    UNION ALL SELECT 'campus_administrator_satellite_director', 'any', 1
    UNION ALL SELECT 'director', 'any', 1
    UNION ALL SELECT 'vice_president', 'any', 1
) AS r
WHERE co.office_name IN ('Digitalization Office', 'Cash Unit')
ON DUPLICATE KEY UPDATE
    evaluator_scope = VALUES(evaluator_scope),
    access_condition = VALUES(access_condition),
    exclude_assigned_target = VALUES(exclude_assigned_target);

INSERT INTO cycle_targets (cycle_id, target_id)
SELECT ec.id, t.id
FROM central_offices AS co
JOIN offices AS o ON o.code = CONCAT('CENTRAL_OFFICE_', co.id)
JOIN targets AS t ON t.office_id = o.id AND t.target_type = 'office'
CROSS JOIN eval_cycles AS ec
WHERE co.office_name IN ('Digitalization Office', 'Cash Unit')
  AND t.active = 1
  AND (ec.status = 'draft'
       OR (ec.status = 'open' AND ec.closes_at > UTC_TIMESTAMP()))
ON DUPLICATE KEY UPDATE target_id = VALUES(target_id);

COMMIT;