ALTER TABLE users
  ADD COLUMN login_failed_attempts TINYINT UNSIGNED NOT NULL DEFAULT 0,
  ADD COLUMN login_attempt_expires_at DATETIME NULL;
