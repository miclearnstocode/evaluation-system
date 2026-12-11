CREATE TABLE IF NOT EXISTS announcements (
  id INT AUTO_INCREMENT PRIMARY KEY,
  title VARCHAR(180) NOT NULL,
  category ENUM('news', 'system_update', 'feature_update') NOT NULL,
  body TEXT NOT NULL,
  published_at DATETIME NULL,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  KEY idx_announcements_public (published_at, id)
);

CREATE TABLE IF NOT EXISTS announcement_files (
  id INT AUTO_INCREMENT PRIMARY KEY,
  announcement_id INT NOT NULL,
  kind ENUM('qr', 'attachment') NOT NULL,
  filename VARCHAR(180) NOT NULL,
  media_type VARCHAR(40) NOT NULL,
  content MEDIUMBLOB NOT NULL,
  KEY idx_announcement_files (announcement_id, id),
  CONSTRAINT fk_announcement_file FOREIGN KEY (announcement_id)
    REFERENCES announcements(id) ON DELETE CASCADE
);
