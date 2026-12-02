-- Behaviour checks, run as the migration user after the role tests.
SELECT nexora_test.expect_true ('BH-01', 'Masking: phone and e-mail removed from audit_log.question',
    $q$SELECT question = 'Revenue Q2? call me on [PHONE] or [EMAIL]' FROM public.audit_log WHERE id = '99999999-0000-4000-8000-000000000001'$q$);
SELECT nexora_test.expect_true ('BH-02', 'Masking keeps business numbers (prices, years)',
    $q$SELECT ops.mask_pii('Sales above 50000000 EGP in 2026, top 10 agents') = 'Sales above 50000000 EGP in 2026, top 10 agents'$q$);
INSERT INTO ops.model_prices (model, usd_per_1m_input, usd_per_1m_output) VALUES ('nexora_test_model_2', 0.5, 2.0);
INSERT INTO public.audit_log (id, channel, event_type, actor, model, tokens_in, tokens_out)
VALUES ('99999999-0000-4000-8000-000000000003', 'web', 'llm_call', 'test', 'nexora_test_model_2', 1000000, 500000);
SELECT nexora_test.expect_true ('BH-03', 'Cost trigger: 1M in x $0.5 + 0.5M out x $2.0 = $1.5',
    $q$SELECT usd_cost = 1.5 FROM public.audit_log WHERE id = '99999999-0000-4000-8000-000000000003'$q$);
SELECT nexora_test.expect_true ('BH-04', 'Unknown model leaves usd_cost NULL (no crash)',
    $q$SELECT usd_cost IS NULL FROM public.audit_log WHERE id = '99999999-0000-4000-8000-000000000002'$q$);
-- Escalation rule 2: 3 blocked requests in a row in one session
INSERT INTO public.audit_log (id, created_at, session_id, channel, event_type, actor, status, error_code)
SELECT gen_random_uuid(), now() - (g || ' seconds')::interval, '77777777-0000-4000-8000-000000000007', 'web',
       'chat_request', 'test', 'blocked', CASE WHEN g = 1 THEN 'SQL_GUARD_REJECTED' ELSE 'UNSAFE_REQUEST' END
FROM generate_series(1, 3) g;
SELECT nexora_test.expect_true ('BH-05', 'should_escalate: 3 blocked in a row -> true',
    $q$SELECT should_escalate AND reason = 'SESSION_BLOCKED_3_TIMES_IN_A_ROW' FROM ops.should_escalate('77777777-0000-4000-8000-000000000007', NULL)$q$);
INSERT INTO public.audit_log (id, session_id, channel, event_type, actor, status)
VALUES (gen_random_uuid(), '77777777-0000-4000-8000-000000000007', 'web', 'chat_request', 'test', 'completed');
SELECT nexora_test.expect_true ('BH-06', 'should_escalate: a completed request breaks the streak -> false',
    $q$SELECT NOT should_escalate FROM ops.should_escalate('77777777-0000-4000-8000-000000000007', NULL)$q$);
-- Escalation rule 1: same workflow failed 3 times in 10 minutes
INSERT INTO public.audit_log (id, channel, event_type, actor, workflow_name)
SELECT gen_random_uuid(), 'system', 'workflow_error', 'system', 'WF-TEST' FROM generate_series(1, 3);
SELECT nexora_test.expect_true ('BH-07', 'should_escalate: workflow failed 3 times in 10 min -> true',
    $q$SELECT should_escalate AND reason = 'WORKFLOW_FAILED_3_TIMES_IN_10_MIN' FROM ops.should_escalate(NULL, 'WF-TEST')$q$);
SELECT nexora_test.expect_true ('BH-08', 'check_alerts: daily cost above a $1 limit fires',
    $q$SELECT EXISTS (SELECT 1 FROM ops.check_alerts(1) WHERE alert_code = 'DAILY_COST_ABOVE_LIMIT')$q$);
-- Sweep: a document stuck in processing for 11 minutes becomes failed / PROCESSING_TIMEOUT
INSERT INTO public.documents (id, filename, bucket, storage_path, mime_type, file_size, status, visibility, uploaded_by)
VALUES ('eeeeeeee-0000-4000-8000-00000000000e', 'stuck.pdf', 'knowledge', 'a/stuck.pdf', 'application/pdf', 1000, 'processing', 'private', '11111111-1111-4111-8111-111111111111');
UPDATE public.documents SET processing_started_at = now() - interval '11 minutes' WHERE id = 'eeeeeeee-0000-4000-8000-00000000000e';
SELECT ops.sweep_stuck_documents();
SELECT nexora_test.expect_true ('BH-09', 'Sweep marks a 11-minute-old processing document as failed / PROCESSING_TIMEOUT',
    $q$SELECT status = 'failed' AND error_code = 'PROCESSING_TIMEOUT' FROM public.documents WHERE id = 'eeeeeeee-0000-4000-8000-00000000000e'$q$);
-- Sweep returns the ids it failed (migration 009)
INSERT INTO public.documents (id, filename, bucket, storage_path, mime_type, file_size, status, visibility, uploaded_by)
VALUES ('eeeeeeee-0000-4000-8000-00000000000f', 'stuck2.pdf', 'knowledge', 'a/stuck2.pdf', 'application/pdf', 1000, 'processing', 'private', '11111111-1111-4111-8111-111111111111');
UPDATE public.documents SET processing_started_at = now() - interval '12 minutes' WHERE id = 'eeeeeeee-0000-4000-8000-00000000000f';
SELECT nexora_test.expect_true ('BH-15', 'Sweep returns the id of the document it failed',
    $q$SELECT count(*) = 1 AND bool_and(document_id = 'eeeeeeee-0000-4000-8000-00000000000f') FROM ops.sweep_stuck_documents()$q$);
-- Retention
INSERT INTO public.audit_log (id, created_at, channel, event_type, actor, question)
VALUES ('99999999-0000-4000-8000-000000000031', now() - interval '31 days', 'web', 'chat_request', 'test', 'old question');
INSERT INTO public.n8n_chat_histories (session_id, message, created_at) VALUES ('old', '{}', now() - interval '31 days');
SELECT ops.apply_retention();
SELECT nexora_test.expect_true ('BH-10', 'Retention clears questions older than 30 days but keeps the row',
    $q$SELECT question IS NULL FROM public.audit_log WHERE id = '99999999-0000-4000-8000-000000000031'$q$);
SELECT nexora_test.expect_true ('BH-11', 'Retention deletes chat memory older than 30 days',
    $q$SELECT NOT EXISTS (SELECT 1 FROM public.n8n_chat_histories WHERE session_id = 'old')$q$);
SELECT nexora_test.expect_true ('BH-12', 'Empty period: February 2026 has no sales in analytics.v_sales',
    $q$SELECT count(*) = 0 FROM analytics.v_sales WHERE sale_date >= '2026-02-01' AND sale_date < '2026-03-01'$q$);
SELECT nexora_test.expect_true ('BH-13', 'v_agents totals count completed sales only',
    $q$SELECT (SELECT sum(completed_deals) FROM analytics.v_agents) = (SELECT count(*) FROM public.sales WHERE status = 'completed')$q$);
SELECT nexora_test.expect_true ('BH-14', 'No analytics view exposes a PII column',
    $q$SELECT NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'analytics'
       AND column_name IN ('customer_id','customer_name','phone','email'))$q$);
