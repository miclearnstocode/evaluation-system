USE evaluation_system;

-- Map the supplied statement text onto existing survey rows by section and position.
-- Participative Leadership and Overall Satisfaction retain their current wording.
START TRANSACTION;

UPDATE questions q
JOIN sections s ON s.id = q.section_id AND s.survey_id = q.survey_id
JOIN surveys v ON v.id = q.survey_id
JOIN (
  SELECT 'Responsiveness and Timeliness' AS section_title, 0 AS sort_order, '1. The Head of Office responded to my inquiry or request within a reasonable time frame.' AS previous_prompt, 'The Head of Office responds to my requests or inquiries within a reasonable period.' AS new_prompt
  UNION ALL SELECT 'Responsiveness and Timeliness', 1, '2. The Head of Office was accessible through appropriate channels when I needed assistance.', 'The Head of Office is accessible through appropriate communication channels when I need assistance.'
  UNION ALL SELECT 'Responsiveness and Timeliness', 2, '3. The Head of Office adopted strategies to make the services of the office easily accessible.', 'The Head of Office provides a clear way to access the services of the office.'
  UNION ALL SELECT 'Responsiveness and Timeliness', 3, '4. The Head of Office fulfilled agreed-upon actions within the expected time frame.', 'The Head of Office completes agreed-upon actions within the communicated timeframe.'
  UNION ALL SELECT 'Responsiveness and Timeliness', 4, '5. The Head of Office took appropriate action to address delays brought to their attention.', 'The Head of Office takes appropriate action to address reported delays.'
  UNION ALL SELECT 'Professionalism and Courtesy', 0, '1. The Head of Office treated me with courtesy and respect.', 'The Head of Office treats me with courtesy and respect.'
  UNION ALL SELECT 'Professionalism and Courtesy', 1, '2. The Head of Office listened attentively and allowed me to express my concerns.', 'The Head of Office listens attentively to my concerns.'
  UNION ALL SELECT 'Professionalism and Courtesy', 2, '3. The Head of Office gave me sufficient opportunity to express my concerns without interruption or dismissal.', 'The Head of Office handles sensitive concerns with discretion.'
  UNION ALL SELECT 'Professionalism and Courtesy', 3, '4. The Head of Office maintained a professional and appropriate manner throughout our interaction', 'The Head of Office demonstrates professional conduct during interactions.'
  UNION ALL SELECT 'Professionalism and Courtesy', 4, '5. The Head of Office treated me fairly and without prejudice.', 'The Head of Office treats stakeholders fairly and without prejudice.'
  UNION ALL SELECT 'Communication and Information Quality', 0, '1. The Head of Office communicated information clearly and in a manner that was easy to understand.', 'The Head of Office communicates information clearly and understandably.'
  UNION ALL SELECT 'Communication and Information Quality', 1, '2. The Head of Office provided accurate and relevant information in response to my inquiries.', 'The Head of Office provides accurate information.'
  UNION ALL SELECT 'Communication and Information Quality', 2, '3. The Head of Office addressed my questions and concerns thoroughly and satisfactorily.', 'The Head of Office provides sufficient information to address my inquiries.'
  UNION ALL SELECT 'Communication and Information Quality', 3, '4. The Head of Office explained office procedures, policies, and requirements in a clear and understandable manner.', 'The Head of Office explains relevant policies, procedures, and requirements in an understandable manner.'
  UNION ALL SELECT 'Communication and Information Quality', 4, '5. The Head of Office provided timely updates and necessary information regarding my requests or concerns.', 'The Head of Office provides timely updates on matters affecting my concerns or requests.'
  UNION ALL SELECT 'Quality of Service', 0, '1. The Head of Office demonstrated competence and expertise in addressing my needs and concerns.', 'The Head of Office demonstrates competence in addressing my needs or concerns.'
  UNION ALL SELECT 'Quality of Service', 1, '2. The Head of Office showed commitment to resolving issues and ensuring satisfactory service outcomes.', 'The Head of Office demonstrates commitment to resolving stakeholder concerns.'
  UNION ALL SELECT 'Quality of Service', 2, '3. The Head of Office demonstrated sound judgment and effective decision-making in handling my concerns.', 'The Head of Office exercises sound judgment in addressing concerns.'
  UNION ALL SELECT 'Quality of Service', 3, '4. The Head of Office ensured that my requests and concerns were handled efficiently and appropriately.', 'The Head of Office ensures that my requests are handled efficiently.'
  UNION ALL SELECT 'Quality of Service', 4, '5. The Head of Office demonstrated accountability and responsibility in ensuring the delivery of quality service.', 'The Head of Office delivers services consistent with established requirements and standards.'
  UNION ALL SELECT 'Transformational Leadership Style', 0, '1. The Head of Office communicates a clear vision that inspires personnel to contribute toward the university''s long-term goals.', 'The Head of Office communicates a clear vision that inspires personnel to contribute to institutional goals.'
  UNION ALL SELECT 'Transformational Leadership Style', 1, '2. The Head of Office empowers personnel to introduce and implement innovative approaches in their respective responsibilities.', 'The Head of Office encourages personnel to introduce innovative approaches to their work.'
  UNION ALL SELECT 'Transformational Leadership Style', 2, '3. The Head of Office recognizes and appreciates the individual achievements and contributions of personnel.', 'The Head of Office recognizes the achievements and contributions of personnel.'
  UNION ALL SELECT 'Transformational Leadership Style', 3, '4. The Head of Office leads by example by demonstrating personal commitment to organizational goals and positive change.', 'The Head of Office demonstrates through personal actions the work standards expected of personnel.'
  UNION ALL SELECT 'Transformational Leadership Style', 4, '5. The Head of Office challenges personnel to question existing practices and critically examine opportunities for improvement.', 'The Head of Office encourages personnel to identify opportunities for improvement.'
  UNION ALL SELECT 'Transformational Leadership Style', 5, '6. The Head of Office promotes inclusive decision-making by providing personnel with opportunities to participate in matters affecting their work.', 'The Head of Office supports the professional development of personnel.'
  UNION ALL SELECT 'Management and Accountability', 0, 'The Head of Office establishes clear priorities for office operations.', 'The Head of Office establishes clear priorities for office operations.'
  UNION ALL SELECT 'Management and Accountability', 1, 'The Head of Office organizes office activities to achieve established objectives.', 'The Head of Office organizes office activities to achieve established objectives.'
  UNION ALL SELECT 'Management and Accountability', 2, 'The Head of Office uses available resources responsibly.', 'The Head of Office uses available resources responsibly.'
  UNION ALL SELECT 'Management and Accountability', 3, 'The Head of Office monitors progress on office activities and commitments.', 'The Head of Office monitors progress on office activities and commitments.'
  UNION ALL SELECT 'Management and Accountability', 4, 'The Head of Office takes responsibility for decisions made within the scope of their authority.', 'The Head of Office takes responsibility for decisions made within the scope of their authority.'
) statements ON statements.section_title = s.title AND statements.sort_order = q.sort_order
SET q.prompt = statements.new_prompt
WHERE v.title = 'EVALUATION OF THE LEADERSHIP AND MANAGEMENT PRACTICES OF DIFFERENT'
  AND v.status = 'published'
  AND q.is_archived = 0
  AND q.question_type = 'scale'
  AND BINARY q.prompt = BINARY statements.previous_prompt
  AND BINARY q.prompt <> BINARY statements.new_prompt;

COMMIT;
