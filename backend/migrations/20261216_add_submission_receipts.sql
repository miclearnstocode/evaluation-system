
CREATE TABLE IF NOT EXISTS evaluation_submission_receipts (
  receipt_key CHAR(64) NOT NULL PRIMARY KEY,
  receipt_payload MEDIUMTEXT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
