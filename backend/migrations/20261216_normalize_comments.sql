-- Back up the database and pause the backend. Apply with the updated backend rollout.
-- Requires the existing fk_comments_score_link constraint on submission_token.
DROP PROCEDURE IF EXISTS normalize_comments;

DELIMITER //
CREATE PROCEDURE normalize_comments()
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.KEY_COLUMN_USAGE
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = 'comments'
          AND CONSTRAINT_NAME = 'fk_comments_score_link'
          AND COLUMN_NAME = 'submission_token'
          AND REFERENCED_TABLE_SCHEMA = DATABASE()
          AND REFERENCED_TABLE_NAME = 'evaluator_response_scores'
          AND REFERENCED_COLUMN_NAME = 'score_link_token'
    ) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Missing comments score-link foreign key.';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM comments cm
        LEFT JOIN evaluator_response_scores s ON s.score_link_token = cm.submission_token
        WHERE s.score_link_token IS NULL
           OR NOT (cm.cycle_id <=> s.cycle_id)
           OR NOT (cm.target_id <=> s.target_id)
    ) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Comments have missing or mismatched linked responses.';
    END IF;

    ALTER TABLE comments
        DROP FOREIGN KEY fk_comments_cycle,
        DROP FOREIGN KEY fk_comments_target,
        DROP INDEX idx_comments_target_status,
        DROP COLUMN cycle_id,
        DROP COLUMN target_id;
END//
DELIMITER ;

CALL normalize_comments();
DROP PROCEDURE normalize_comments;


//response_counts drop this table