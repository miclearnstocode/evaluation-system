USE evaluation_system;

ALTER TABLE participation
  ADD COLUMN response_enabled TINYINT(1) NOT NULL DEFAULT 1 AFTER submitted_at;
