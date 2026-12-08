USE evaluation_system;

CREATE TABLE offices (
  id INT AUTO_INCREMENT PRIMARY KEY,
  code VARCHAR(50) NOT NULL UNIQUE,
  title VARCHAR(255) NOT NULL,
  evaluator_roles SET(
    'teaching_faculty',
    'non_teaching_staff',
    'campus_administrator_satellite_director',
    'director',
    'vice_president'
  ) NOT NULL DEFAULT '',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

SET @drop_check = IF(VERSION() LIKE '%MariaDB%', 'DROP CONSTRAINT', 'DROP CHECK');
SET @drop_target_checks = CONCAT(
  'ALTER TABLE targets ', @drop_check, ' ck_targets_exactly_one_reference, ',
  @drop_check, ' ck_targets_type_reference'
);
PREPARE drop_target_checks FROM @drop_target_checks;
EXECUTE drop_target_checks;
DEALLOCATE PREPARE drop_target_checks;

ALTER TABLE targets
  MODIFY COLUMN target_type ENUM(
    'vice_president',
    'campus_administrator',
    'satellite_college_director',
    'director',
    'rde_director',
    'rde_center_director',
    'office'
  ) NOT NULL,
  ADD COLUMN office_id INT NULL AFTER rde_center_director_id,
  DROP INDEX uq_target_type_ref,
  DROP COLUMN target_ref_id,
  ADD COLUMN target_ref_id INT GENERATED ALWAYS AS (
    COALESCE(
      vice_president_id,
      campus_administrator_id,
      satellite_college_director_id,
      director_id,
      rde_director_id,
      rde_center_director_id,
      office_id
    )
  ) STORED AFTER office_id,
  ADD UNIQUE KEY uq_target_type_ref (target_type, target_ref_id),
  ADD CONSTRAINT fk_targets_office
    FOREIGN KEY (office_id) REFERENCES offices(id) ON DELETE CASCADE,
  ADD CONSTRAINT ck_targets_exactly_one_reference CHECK (
    (vice_president_id IS NOT NULL) +
    (campus_administrator_id IS NOT NULL) +
    (satellite_college_director_id IS NOT NULL) +
    (director_id IS NOT NULL) +
    (rde_director_id IS NOT NULL) +
    (rde_center_director_id IS NOT NULL) +
    (office_id IS NOT NULL) = 1
  ),
  ADD CONSTRAINT ck_targets_type_reference CHECK (
    (target_type = 'vice_president' AND vice_president_id IS NOT NULL) OR
    (target_type = 'campus_administrator' AND campus_administrator_id IS NOT NULL) OR
    (target_type = 'satellite_college_director' AND satellite_college_director_id IS NOT NULL) OR
    (target_type = 'director' AND director_id IS NOT NULL) OR
    (target_type = 'rde_director' AND rde_director_id IS NOT NULL) OR
    (target_type = 'rde_center_director' AND rde_center_director_id IS NOT NULL) OR
    (target_type = 'office' AND office_id IS NOT NULL)
  );

ALTER TABLE eval_cycles
  MODIFY COLUMN target_type ENUM(
    'all',
    'vice_president',
    'campus_administrator',
    'satellite_college_director',
    'director',
    'rde_director',
    'rde_center_director',
    'office'
  ) NOT NULL DEFAULT 'all';

CREATE OR REPLACE VIEW target_catalog AS
SELECT
  t.id,
  t.target_type,
  t.target_ref_id,
  t.campus_id,
  t.is_central,
  t.active,
  vp.code,
  vp.title AS name
FROM targets t
JOIN vice_presidents vp
  ON t.target_type = 'vice_president' AND t.vice_president_id = vp.id
UNION ALL
SELECT t.id, t.target_type, t.target_ref_id, t.campus_id, t.is_central, t.active, ca.code, ca.title
FROM targets t
JOIN campus_administrators ca
  ON t.target_type = 'campus_administrator' AND t.campus_administrator_id = ca.id
UNION ALL
SELECT t.id, t.target_type, t.target_ref_id, t.campus_id, t.is_central, t.active, scd.code, scd.title
FROM targets t
JOIN satellite_college_directors scd
  ON t.target_type = 'satellite_college_director' AND t.satellite_college_director_id = scd.id
UNION ALL
SELECT t.id, t.target_type, t.target_ref_id, t.campus_id, t.is_central, t.active, d.code, d.title
FROM targets t
JOIN directors d
  ON t.target_type = 'director' AND t.director_id = d.id
UNION ALL
SELECT t.id, t.target_type, t.target_ref_id, t.campus_id, t.is_central, t.active, rd.code, rd.title
FROM targets t
JOIN rde_directors rd
  ON t.target_type = 'rde_director' AND t.rde_director_id = rd.id
UNION ALL
SELECT t.id, t.target_type, t.target_ref_id, t.campus_id, t.is_central, t.active, rcd.code, rcd.title
FROM targets t
JOIN rde_center_directors rcd
  ON t.target_type = 'rde_center_director' AND t.rde_center_director_id = rcd.id
UNION ALL
SELECT t.id, t.target_type, t.target_ref_id, t.campus_id, t.is_central, t.active, o.code, o.title
FROM targets t
JOIN offices o
  ON t.target_type = 'office' AND t.office_id = o.id;
