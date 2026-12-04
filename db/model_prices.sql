-- =====================================================================
-- NEXORA — ops.model_prices seed
-- Run after migrations 001..010 to replace the placeholder CHANGE_ME rows
-- so the audit_log cost trigger (ops.audit_log_before_insert) can fill
-- audit_log.usd_cost for the models configured in n8n.
--
-- Model names must match EXACTLY what n8n writes into audit_log.model.
-- Models used by the workflows in ai-automation/workflows/:
--   openai/gpt-oss-120b    Groq   – WF-1 P-CLASSIFY, WF-2 P-SQL, WF-4 P-RAG, WF-5 P-INSIGHT
--   gemini-3.5-flash-lite  Gemini – WF-7 P-DIGEST
--   gemini-embedding-001   Gemini – WF-4 query embedding, WF-6 ingestion (audit row from WF-6)
-- (Groq/Gemini may return a slightly different model string in the API reply;
--  check SELECT DISTINCT model FROM audit_log after the first live run.)
-- =====================================================================

DELETE FROM ops.model_prices WHERE model LIKE 'CHANGE_ME%';

-- Gemini free tier, as configured by the team (0 USD while on the free tier).
INSERT INTO ops.model_prices (model, usd_per_1m_input, usd_per_1m_output)
VALUES
  ('gemini-2.5-flash-lite', 0.00, 0.00),
  ('gemini-2.0-flash-lite', 0.00, 0.00),
  ('gemini-3-flash-preview', 0.00, 0.00),
  ('text-embedding-004', 0.00, 0.00),
  ('gemini-embedding-001', 0.00, 0.00)
ON CONFLICT (model) DO UPDATE
SET usd_per_1m_input = EXCLUDED.usd_per_1m_input,
    usd_per_1m_output = EXCLUDED.usd_per_1m_output,
    updated_at = now();

-- ---------------------------------------------------------------------
-- PRICES NOT SET ON PURPOSE (unverified):
--   openai/gpt-oss-120b, gemini-3.5-flash-lite
-- Until a row exists, usd_cost stays NULL for these calls; the Monitoring
-- page reports them as "unpriced calls" instead of showing a false 0, and
-- ops.check_alerts' DAILY_COST_ABOVE_LIMIT cannot see their cost.
--
-- To set them, copy the CURRENT price per 1M tokens from the provider's
-- official pricing page (Groq: groq.com/pricing; Google: ai.google.dev/pricing),
-- then uncomment and fill in:
--
-- INSERT INTO ops.model_prices (model, usd_per_1m_input, usd_per_1m_output)
-- VALUES
--   ('openai/gpt-oss-120b',   <input USD per 1M>, <output USD per 1M>),
--   ('gemini-3.5-flash-lite', <input USD per 1M>, <output USD per 1M>)
-- ON CONFLICT (model) DO UPDATE
-- SET usd_per_1m_input = EXCLUDED.usd_per_1m_input,
--     usd_per_1m_output = EXCLUDED.usd_per_1m_output,
--     updated_at = now();
-- ---------------------------------------------------------------------
