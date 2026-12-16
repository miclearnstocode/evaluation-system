-- Apply after creating and seeding evaluation_role_targets and adding any new targets.
ALTER TABLE users
    MODIFY COLUMN position_role ENUM(
        'teaching_faculty',
        'non_teaching_staff',
        'student_leader',
        'campus_administrator_satellite_director',
        'director',
        'vice_president',
        'head_of_office'
    ) NULL;

INSERT INTO evaluation_role_targets
    (evaluator_role, target_id, evaluator_scope, access_condition, exclude_assigned_target)
SELECT 'head_of_office', id, 'any', 'any', 1
FROM targets
WHERE active = 1
ON DUPLICATE KEY UPDATE
    evaluator_scope = VALUES(evaluator_scope),
    access_condition = VALUES(access_condition),
    exclude_assigned_target = VALUES(exclude_assigned_target);
