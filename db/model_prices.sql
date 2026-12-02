-- =====================================================================
-- NEXORA — ops.model_prices seed (Gemini free-tier / active models)
-- Run after migrations 001..009 to replace placeholder CHANGE_ME rows
-- so the audit_log cost trigger matches the models configured in n8n.
-- =====================================================================

DELETE FROM ops.model_prices WHERE model LIKE 'CHANGE_ME%';

INSERT INTO ops.model_prices (model, usd_per_1m_input, usd_per_1m_output)
VALUES
  ('gemini-2.5-flash-lite', 0.00, 0.00),
  ('gemini-2.0-flash-lite', 0.00, 0.00),
  ('gemini-3-flash-preview', 0.00, 0.00),
  ('text-embedding-004', 0.00, 0.00),
  ('gemini-embedding-001', 0.00, 0.00)
ON CONFLICT (model) DO UPDATE
SET usd_per_1m_input = EXCLUDED.usd_per_1m_input,
    usd_per_1m_output = EXCLUDED.usd_per_1m_output;
