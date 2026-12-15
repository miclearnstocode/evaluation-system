DROP PROCEDURE IF EXISTS normalize_evaluator_answers;

DELIMITER //

CREATE PROCEDURE normalize_evaluator_answers()
BEGIN
    IF EXISTS (
        SELECT 1
        FROM evaluator_answers a
        LEFT JOIN evaluator_response_scores s ON s.response_id = a.response_id
        WHERE s.response_id IS NULL
           OR a.cycle_id <> s.cycle_id
           OR a.target_id <> s.target_id
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Evaluator answers have missing or mismatched response scores.';
    END IF;

    ALTER TABLE evaluator_answers
        DROP FOREIGN KEY fk_answers_cycle,
        DROP FOREIGN KEY fk_answers_target,
        DROP INDEX idx_answers_result,
        DROP COLUMN cycle_id,
        DROP COLUMN target_id,
        ADD CONSTRAINT fk_answers_response
            FOREIGN KEY (response_id) REFERENCES evaluator_response_scores(response_id)
            ON DELETE CASCADE;
END//

DELIMITER ;

CALL normalize_evaluator_answers();
DROP PROCEDURE normalize_evaluator_answers;
