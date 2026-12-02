-- =====================================================================
-- NEXORA — 008: scheduled jobs (pg_cron)
-- Contract: v1.4.1, section 11.2 + D8
-- 30-day retention, every day at 01:00 UTC (03:00 Cairo).
-- The document sweep (every 5 minutes) runs from n8n (D11), not here.
-- =====================================================================

-- Re-running this file is safe: remove the old job first if it exists.
SELECT cron.unschedule(jobid)
FROM cron.job
WHERE jobname = 'nexora-retention';

SELECT cron.schedule(
    'nexora-retention',
    '0 1 * * *',
    $$SELECT ops.apply_retention();$$
);
