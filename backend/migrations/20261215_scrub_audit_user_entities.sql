UPDATE admin_audit_log
SET entity_id = NULL
WHERE entity IN ('user', 'evaluator_response', 'evaluator_response_access')
  AND entity_id IS NOT NULL;
