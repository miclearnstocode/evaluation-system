USE evaluation_system;

ALTER TABLE eval_cycles
  ADD COLUMN IF NOT EXISTS min_completion_pct DECIMAL(5,2) NOT NULL DEFAULT 60.00
  CHECK (min_completion_pct BETWEEN 0 AND 100);
