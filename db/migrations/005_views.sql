-- =====================================================================
-- NEXORA — 005: analytics and ops views
-- Contract: v1.4.1, section 6.4 + D10
--
-- security_invoker decision (contract 6.4 asks us to evaluate it):
--   We use security_invoker = false (the Postgres default) and give the views
--   to a dedicated owner, nexora_views_owner, that can read ONLY the base
--   tables the views need (never customers).
--   Why: with security_invoker = true, nexora_readonly would need SELECT on
--   the raw tables (sales, properties, agents). That breaks the acceptance
--   test "nexora_readonly fails on any raw table" and lets the AI bypass the
--   views. With a definer-style view, the AI role can read the view columns
--   and nothing else. RLS on the base tables still applies to the owner
--   (it is not a superuser and has no BYPASSRLS), so it gets explicit
--   read-only policies in migration 007.
-- =====================================================================

-- ---------------------------------------------------------------------
-- analytics.v_sales — every sale with its property facts. Filter
-- status = 'completed' for revenue (contract 6.3).
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW analytics.v_sales
WITH (security_invoker = false, security_barrier = true) AS
SELECT
    s.id                                          AS sale_id,
    s.sale_date,
    date_trunc('month', s.sale_date)::date        AS sale_month,    -- first day of the month
    extract(quarter FROM s.sale_date)::integer    AS sale_quarter,  -- 1..4, calendar quarters
    extract(year    FROM s.sale_date)::integer    AS sale_year,
    s.sale_price,
    s.commission_amount,
    s.status,
    s.property_id,
    s.agent_id,
    p.city,
    p.district,
    p.property_type,
    p.area_sqm
FROM public.sales      s
JOIN public.properties p ON p.id = s.property_id;

COMMENT ON VIEW analytics.v_sales IS
    'One row per sale (all statuses). Revenue = SUM(sale_price) WHERE status = ''completed''. EGP. No PII.';

-- ---------------------------------------------------------------------
-- analytics.v_agents — totals count COMPLETED sales only (contract 6.4)
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW analytics.v_agents
WITH (security_invoker = false, security_barrier = true) AS
SELECT
    a.id                                                                   AS agent_id,
    a.agent_code,
    a.team,
    a.active,
    count(s.id)                                                            AS completed_deals,
    coalesce(sum(s.sale_price), 0)::numeric(16,2)                          AS total_revenue,
    coalesce(sum(s.commission_amount), 0)::numeric(16,2)                   AS total_commission
FROM public.agents a
LEFT JOIN public.sales s
       ON s.agent_id = a.id
      AND s.status = 'completed'
GROUP BY a.id, a.agent_code, a.team, a.active;

COMMENT ON VIEW analytics.v_agents IS
    'One row per agent. completed_deals, total_revenue and total_commission use completed sales only. No personal names.';

-- ---------------------------------------------------------------------
-- analytics.v_properties
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW analytics.v_properties
WITH (security_invoker = false, security_barrier = true) AS
SELECT
    p.id            AS property_id,
    p.property_code,
    p.city,
    p.district,
    p.property_type,
    p.area_sqm,
    p.listing_price,
    p.status
FROM public.properties p;

COMMENT ON VIEW analytics.v_properties IS 'One row per property. listing_price in EGP.';

-- ---------------------------------------------------------------------
-- ops views (Monitoring page, contract 10.3 + A.4 + D10)
-- Days are calendar days in Africa/Cairo.
-- Assumption: WF-1 writes ONE 'chat_request' row per request when it ends,
-- with the final status (completed / blocked / failed) and duration_ms.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW ops.v_daily_cost
WITH (security_invoker = false) AS
SELECT
    (l.created_at AT TIME ZONE 'Africa/Cairo')::date   AS day,
    l.model,
    count(DISTINCT l.request_id)                       AS requests,
    coalesce(sum(l.tokens_in), 0)::bigint              AS tokens_in,
    coalesce(sum(l.tokens_out), 0)::bigint             AS tokens_out,
    coalesce(sum(l.usd_cost), 0)::numeric(14,6)        AS cost_usd
FROM public.audit_log l
WHERE l.model IS NOT NULL
GROUP BY 1, 2;

CREATE OR REPLACE VIEW ops.v_daily_health
WITH (security_invoker = false) AS
SELECT
    (l.created_at AT TIME ZONE 'Africa/Cairo')::date                         AS day,
    count(*) FILTER (WHERE l.event_type = 'chat_request')                   AS requests,
    count(*) FILTER (WHERE l.event_type = 'chat_request' AND l.status = 'completed') AS completed,
    count(*) FILTER (WHERE l.event_type = 'chat_request' AND l.status = 'blocked')   AS blocked,
    count(*) FILTER (WHERE l.event_type = 'chat_request' AND l.status = 'failed')    AS failed,
    (percentile_cont(0.95) WITHIN GROUP (ORDER BY l.duration_ms)
        FILTER (WHERE l.event_type = 'chat_request'))::integer              AS p95_duration_ms,
    count(*) FILTER (WHERE l.event_type = 'escalated')                      AS escalations
FROM public.audit_log l
GROUP BY 1;

CREATE OR REPLACE VIEW ops.v_recent_issues
WITH (security_invoker = false) AS
SELECT
    l.created_at,
    l.request_id,
    l.status,
    l.error_code,
    l.duration_ms
FROM public.audit_log l
WHERE l.event_type = 'chat_request'
  AND l.status IN ('blocked', 'failed')
ORDER BY l.created_at DESC
LIMIT 20;

-- Hand the views to the dedicated owner (see the decision at the top).
-- A new owner needs USAGE + CREATE on the schema.
GRANT USAGE, CREATE ON SCHEMA analytics TO nexora_views_owner;
GRANT USAGE, CREATE ON SCHEMA ops       TO nexora_views_owner;

ALTER VIEW analytics.v_sales      OWNER TO nexora_views_owner;
ALTER VIEW analytics.v_agents     OWNER TO nexora_views_owner;
ALTER VIEW analytics.v_properties OWNER TO nexora_views_owner;
ALTER VIEW ops.v_daily_cost       OWNER TO nexora_views_owner;
ALTER VIEW ops.v_daily_health     OWNER TO nexora_views_owner;
ALTER VIEW ops.v_recent_issues    OWNER TO nexora_views_owner;
