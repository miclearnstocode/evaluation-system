-- Back up the database and pause the backend before applying.
-- Requires the normalized response_id foreign key.
DROP PROCEDURE IF EXISTS normalize_answer_response_link;

DELIMITER //
CREATE PROCEDURE normalize_answer_response_link()
BEGIN
    DECLARE has_submission_token BOOLEAN DEFAULT FALSE;

    IF NOT EXISTS (
        SELECT 1 FROM information_schema.KEY_COLUMN_USAGE
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = 'evaluator_answers'
          AND COLUMN_NAME = 'response_id'
          AND REFERENCED_TABLE_SCHEMA = DATABASE()
          AND REFERENCED_TABLE_NAME = 'evaluator_response_scores'
          AND REFERENCED_COLUMN_NAME = 'response_id'
    ) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Missing evaluator_answers response_id foreign key.';
    END IF;

    SET has_submission_token = EXISTS (
        SELECT 1 FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = 'evaluator_answers'
          AND COLUMN_NAME = 'submission_token'
    );

    IF has_submission_token THEN
        IF EXISTS (
            SELECT 1
            FROM evaluator_answers a
            LEFT JOIN evaluator_response_scores s ON s.response_id = a.response_id
            WHERE s.response_id IS NULL
               OR NOT (a.submission_token <=> s.score_link_token)
        ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Answers have missing or mismatched linked responses.';
        END IF;

        ALTER TABLE evaluator_answers
            DROP FOREIGN KEY fk_answers_score_link,
            DROP INDEX idx_answers_submission,
            DROP COLUMN submission_token;
    END IF;
END//
DELIMITER ;

CALL normalize_answer_response_link();
DROP PROCEDURE normalize_answer_response_link;
