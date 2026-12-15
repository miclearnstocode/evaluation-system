SET @trial_password_hash = 'scrypt:32768:8:1$G5jspJYqmwk8Cj4Q$6721ebf084e24834ee85c5e1e2cb759b9763cc035275724b2ad3746a68e532e35a751682119474f3ec1bf2a089ad98a89e0e24db6a975a1e645d15ea01771fb8';

INSERT INTO users (
    email, password_hash, first_name, last_name,
    role, position_role, years_of_service, active
) VALUES
    ('kmc@capsu.edu.ph', @trial_password_hash, 'Trial', 'Faculty',
     'evaluator', 'teaching_faculty', '1_5', 1),
    ('tmc@capsu.edu.ph', @trial_password_hash, 'Trial', 'Staff',
     'evaluator', 'non_teaching_staff', '1_5', 1),
    ('generalservices@capsu.edu.ph', @trial_password_hash, 'Trial', 'Student Leader',
     'evaluator', 'student_leader', NULL, 1),
    ('rjalatoza@capsu.edu.ph', @trial_password_hash, 'Trial', 'Campus Administrator',
     'evaluator', 'campus_administrator_satellite_director', '1_5', 1),
    ('certificates@capsu.edu.ph', @trial_password_hash, 'Trial', 'Director',
     'evaluator', 'director', '1_5', 1)
ON DUPLICATE KEY UPDATE email = users.email;

shared password
MavreuJ5rSgBV8UwyWHz