-- Select the intended database in phpMyAdmin before running this migration.

START TRANSACTION;

INSERT INTO rde_directors (code, title)
VALUES ('IPMO', 'Intellectual Property Management Office (IPMO)')
ON DUPLICATE KEY UPDATE
    title = VALUES(title);

UPDATE targets AS t
JOIN directors AS d
    ON d.id = t.director_id
JOIN rde_directors AS rd
    ON rd.code = 'IPMO'
SET t.target_type = 'rde_director',
    t.director_id = NULL,
    t.rde_director_id = rd.id
WHERE t.target_type = 'director'
  AND d.code = 'IPMO';

DELETE FROM directors
WHERE code = 'IPMO';

INSERT IGNORE INTO targets (target_type, rde_director_id, campus_id, is_central)
SELECT 'rde_director', rd.id, NULL, 0
FROM rde_directors AS rd
WHERE rd.code = 'IPMO';

INSERT IGNORE INTO cycle_targets (cycle_id, target_id)
SELECT c.id, t.id
FROM eval_cycles AS c
JOIN targets AS t
    ON t.target_type = 'rde_director'
JOIN rde_directors AS rd
    ON rd.id = t.rde_director_id
WHERE rd.code = 'IPMO'
  AND t.active = 1
  AND c.target_type IN ('all', 'rde_director')
  AND (
      c.status = 'draft'
      OR (c.status = 'open' AND c.closes_at > UTC_TIMESTAMP())
  );

COMMIT;

SELECT rd.code, rd.title, t.id AS target_id, t.target_type
FROM rde_directors AS rd
LEFT JOIN targets AS t
    ON t.rde_director_id = rd.id
   AND t.target_type = 'rde_director'
WHERE rd.code = 'IPMO';

SELECT COUNT(*) AS ipmo_rows_remaining_in_directors
FROM directors
WHERE code = 'IPMO';