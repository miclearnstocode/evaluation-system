USE evaluation_system;

START TRANSACTION;

INSERT INTO sections (survey_id, title, sort_order)
SELECT v.id, 'Management and Accountability', MIN(overall.sort_order) - 1
FROM surveys v
JOIN sections overall ON overall.survey_id = v.id AND overall.title = 'Overall Satisfaction'
WHERE v.title = 'EVALUATION OF THE LEADERSHIP AND MANAGEMENT PRACTICES OF DIFFERENT'
  AND v.status = 'published'
  AND NOT EXISTS (
    SELECT 1 FROM sections current_module
    WHERE current_module.survey_id = v.id
      AND current_module.title = 'Management and Accountability'
  )
GROUP BY v.id;

UPDATE questions q
JOIN sections s ON s.id = q.section_id
JOIN surveys v ON v.id = s.survey_id
SET q.prompt = SUBSTRING(q.prompt, 6)
WHERE v.title = 'EVALUATION OF THE LEADERSHIP AND MANAGEMENT PRACTICES OF DIFFERENT'
  AND v.status = 'published'
  AND s.title = 'Management and Accountability'
  AND q.prompt REGEXP '^MA[1-5][.] ';

INSERT INTO questions (
  survey_id, section_id, prompt, question_type, is_required,
  sort_order, scale_min, scale_max, weight, min_label, max_label
)
SELECT s.survey_id, s.id, indicators.prompt, 'scale', 0,
       indicators.sort_order, 1, 5, 1.00, '', ''
FROM sections s
JOIN surveys v ON v.id = s.survey_id
CROSS JOIN (
  SELECT 0 AS sort_order, 'The Head of Office establishes clear priorities for office operations.' AS prompt
  UNION ALL SELECT 1, 'The Head of Office organizes office activities to achieve established objectives.'
  UNION ALL SELECT 2, 'The Head of Office uses available resources responsibly.'
  UNION ALL SELECT 3, 'The Head of Office monitors progress on office activities and commitments.'
  UNION ALL SELECT 4, 'The Head of Office takes responsibility for decisions made within the scope of their authority.'
) indicators
WHERE v.title = 'EVALUATION OF THE LEADERSHIP AND MANAGEMENT PRACTICES OF DIFFERENT'
  AND v.status = 'published'
  AND s.title = 'Management and Accountability'
  AND NOT EXISTS (
    SELECT 1 FROM questions existing
    WHERE existing.section_id = s.id AND existing.prompt = indicators.prompt
  );

COMMIT;
