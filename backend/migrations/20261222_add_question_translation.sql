ALTER TABLE sections
  ADD COLUMN translation TEXT NULL AFTER title;

ALTER TABLE questions
  ADD COLUMN translation TEXT NULL AFTER prompt;
