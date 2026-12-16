DROP PROCEDURE IF EXISTS link_response_submission_tokens;

DELIMITER //

CREATE PROCEDURE link_response_submission_tokens()
BEGIN
    IF EXISTS (
        SELECT 1
        FROM comments child
        LEFT JOIN evaluator_response_scores score
            ON score.score_link_token = child.submission_token
        WHERE score.score_link_token IS NULL
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'comments has orphaned submission tokens.';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM evaluator_answers child
        LEFT JOIN evaluator_response_scores score
            ON score.score_link_token = child.submission_token
        WHERE score.score_link_token IS NULL
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'evaluator_answers has orphaned submission tokens.';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM information_schema.REFERENTIAL_CONSTRAINTS
        WHERE CONSTRAINT_SCHEMA = DATABASE()
          AND TABLE_NAME = 'comments'
          AND CONSTRAINT_NAME = 'fk_comments_score_link'
    ) THEN
        ALTER TABLE comments
            ADD CONSTRAINT fk_comments_score_link
                FOREIGN KEY (submission_token)
                REFERENCES evaluator_response_scores(score_link_token)
                ON DELETE CASCADE ON UPDATE CASCADE;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM information_schema.REFERENTIAL_CONSTRAINTS
        WHERE CONSTRAINT_SCHEMA = DATABASE()
          AND TABLE_NAME = 'evaluator_answers'
          AND CONSTRAINT_NAME = 'fk_answers_score_link'
    ) THEN
        ALTER TABLE evaluator_answers
            ADD CONSTRAINT fk_answers_score_link
                FOREIGN KEY (submission_token)
                REFERENCES evaluator_response_scores(score_link_token)
                ON DELETE CASCADE ON UPDATE CASCADE;
    END IF;
END//

DELIMITER ;

CALL link_response_submission_tokens();
DROP PROCEDURE link_response_submission_tokens;
