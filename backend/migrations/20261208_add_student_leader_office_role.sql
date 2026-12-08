USE evaluation_system;

ALTER TABLE offices
  MODIFY COLUMN evaluator_roles SET(
    'teaching_faculty',
    'non_teaching_staff',
    'campus_administrator_satellite_director',
    'director',
    'vice_president',
    'student_leader'
  ) NOT NULL DEFAULT '';
