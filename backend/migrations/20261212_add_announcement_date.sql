ALTER TABLE announcements ADD COLUMN announcement_date DATE NULL AFTER published_at;

UPDATE announcements
SET announcement_date = DATE(published_at + INTERVAL 8 HOUR)
WHERE announcement_date IS NULL AND published_at IS NOT NULL;
