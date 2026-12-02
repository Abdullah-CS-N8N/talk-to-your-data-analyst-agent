-- =====================================================================
-- NEXORA — seed data (contract 6.1)
-- Fake but realistic data for 2025-01 .. 2026-10. Currency: EGP.
--   * 6 cities, 18 districts, 6 property types
--   * 12 agents in 3 teams with clearly different performance
--     (A11 hired Sep 2025; A12 inactive since Jul 2025)
--   * 420 sales with seasons (summer is slow), all 3 statuses
--   * February 2026 has NO sales on purpose (empty-period test)
--   * 300 fake customers (PII lives only in public.customers)
-- Deterministic: setseed() makes every run produce the same numbers,
-- so the eval "expected values" stay stable.
-- Run AFTER all migrations, as the migration user (postgres).
-- =====================================================================

BEGIN;

-- Start clean (safe to re-run on a dev database).
TRUNCATE public.sales, public.customers, public.agents, public.properties RESTART IDENTITY CASCADE;

SELECT setseed(0.42);

-- ---------------------------------------------------------------------
-- Agents
-- ---------------------------------------------------------------------
INSERT INTO public.agents (agent_code, team, hire_date, active) VALUES
    ('A01', 'East',  '2021-03-01', true),
    ('A02', 'East',  '2022-01-15', true),
    ('A03', 'East',  '2023-06-01', true),
    ('A04', 'East',  '2024-02-01', true),
    ('A05', 'West',  '2020-09-01', true),
    ('A06', 'West',  '2022-05-01', true),
    ('A07', 'West',  '2023-11-01', true),
    ('A08', 'West',  '2024-04-01', true),
    ('A09', 'Coast', '2021-07-01', true),
    ('A10', 'Coast', '2023-02-01', true),
    ('A11', 'Coast', '2025-09-01', true),    -- new hire: sales only from Sep 2025
    ('A12', 'Coast', '2019-01-10', false);   -- left the company: sales only until Jun 2025

-- ---------------------------------------------------------------------
-- Customers (fake PII)
-- ---------------------------------------------------------------------
INSERT INTO public.customers (customer_name, phone, email, created_at)
SELECT
    fn || ' ' || ln,
    '01' || (ARRAY['0','1','2','5'])[1 + floor(random() * 4)::int] || lpad(floor(random() * 100000000)::text, 8, '0'),
    lower(fn) || '.' || lower(ln) || g || '@example.com',
    timestamptz '2024-10-01' + random() * interval '700 days'
FROM generate_series(1, 300) AS g,
LATERAL (SELECT
    (ARRAY['Ahmed','Mohamed','Mahmoud','Omar','Youssef','Karim','Hany','Tarek','Mostafa','Amr',
           'Sara','Mona','Nour','Yasmin','Heba','Dina','Rana','Laila','Aya','Salma'])[1 + floor(random() * 20)::int] AS fn,
    (ARRAY['Hassan','Ali','Ibrahim','Mahmoud','Saad','Fahmy','Nabil','Adel','Samir','Farouk',
           'Kamal','Ezzat','Ramadan','Shawky','Zaki'])[1 + floor(random() * 15)::int] AS ln
    WHERE g > 0) n;

-- ---------------------------------------------------------------------
-- Properties: 460 units. Price = area x city price per sqm x type factor.
-- ---------------------------------------------------------------------
WITH city_district AS (
    SELECT * FROM (VALUES
        ('Cairo',          'Maadi',           45000),
        ('Cairo',          'Zamalek',         60000),
        ('Cairo',          'Nasr City',       32000),
        ('Giza',           'Dokki',           40000),
        ('Giza',           'Mohandessin',     42000),
        ('Giza',           'Haram',           24000),
        ('Alexandria',     'Smouha',          30000),
        ('Alexandria',     'Sidi Gaber',      27000),
        ('Alexandria',     'Miami',           22000),
        ('New Cairo',      'Fifth Settlement',55000),
        ('New Cairo',      'Rehab',           38000),
        ('New Cairo',      'Madinaty',        40000),
        ('6th of October', 'First District',  25000),
        ('6th of October', 'Hadayek October', 20000),
        ('6th of October', 'Dreamland',       30000),
        ('Sheikh Zayed',   'Beverly Hills',   52000),
        ('Sheikh Zayed',   'Westown',         48000),
        ('Sheikh Zayed',   'Zayed 2000',      35000)
    ) AS t(city, district, price_sqm)
),
cd AS (SELECT row_number() OVER () AS n, * FROM city_district),
types AS (
    SELECT * FROM (VALUES
        (1, 'apartment',  80, 180, 1.00),
        (2, 'studio',     40,  70, 1.05),
        (3, 'duplex',    180, 300, 1.10),
        (4, 'townhouse', 200, 320, 1.15),
        (5, 'villa',     300, 600, 1.25),
        (6, 'commercial', 50, 200, 1.30)
    ) AS t(n, property_type, min_area, max_area, factor)
),
picks AS (
    SELECT
        g,
        -- more apartments, fewer villas and commercial units
        (ARRAY[1,1,1,1,1,2,2,3,3,4,4,5,5,6])[1 + floor(random() * 14)::int] AS type_n,
        1 + floor(random() * 18)::int AS cd_n,
        random() AS r_area,
        random() AS r_price
    FROM generate_series(1, 460) AS g
)
INSERT INTO public.properties (property_code, city, district, property_type, area_sqm, listing_price, status, created_at)
SELECT
    'P-' || lpad(p.g::text, 4, '0'),
    cd.city,
    cd.district,
    t.property_type,
    round((t.min_area + p.r_area * (t.max_area - t.min_area))::numeric, 0),
    round(((t.min_area + p.r_area * (t.max_area - t.min_area)) * cd.price_sqm * t.factor
           * (0.92 + p.r_price * 0.16))::numeric, -3),
    'available',
    timestamptz '2024-06-01' + p.g * interval '1 day'
FROM picks p
JOIN cd    ON cd.n = p.cd_n
JOIN types t ON t.n = p.type_n;

-- ---------------------------------------------------------------------
-- Sales: fixed count per month (seasons), February 2026 = 0.
-- Agents picked by weight; each property sold at most once.
-- ---------------------------------------------------------------------
DO $$
DECLARE
    m             record;
    i             integer;
    v_date        date;
    v_agent       bigint;
    v_prop        record;
    v_status      text;
    v_price       numeric;
    v_rate        numeric;
    v_total_w     numeric;
    v_r           numeric;
    v_acc         numeric;
    ag            record;
    v_prop_cursor integer := 0;
BEGIN
    -- shuffled property order (deterministic because of setseed above)
    CREATE TEMP TABLE prop_order ON COMMIT DROP AS
        SELECT id, listing_price, row_number() OVER (ORDER BY random()) AS rn
        FROM public.properties;

    -- agent weights = performance spread
    CREATE TEMP TABLE agent_weight ON COMMIT DROP AS
        SELECT a.id, a.agent_code, a.team, w.weight
        FROM public.agents a
        JOIN (VALUES ('A01',14),('A02',12),('A03',9),('A04',6),
                     ('A05',13),('A06',10),('A07',7),('A08',4),
                     ('A09',11),('A10',8),('A11',5),('A12',6)) AS w(code, weight)
          ON w.code = a.agent_code;

    FOR m IN
        SELECT * FROM (VALUES
            (date '2025-01-01', 14), (date '2025-02-01', 16), (date '2025-03-01', 22),
            (date '2025-04-01', 20), (date '2025-05-01', 24), (date '2025-06-01', 18),
            (date '2025-07-01', 12), (date '2025-08-01', 11), (date '2025-09-01', 19),
            (date '2025-10-01', 23), (date '2025-11-01', 25), (date '2025-12-01', 27),
            (date '2026-01-01', 18), (date '2026-02-01',  0), (date '2026-03-01', 25),
            (date '2026-04-01', 23), (date '2026-05-01', 27), (date '2026-06-01', 21),
            (date '2026-07-01', 14), (date '2026-08-01', 13), (date '2026-09-01', 22),
            (date '2026-10-01', 26)
        ) AS t(month_start, n_sales)
        ORDER BY month_start
    LOOP
        FOR i IN 1 .. m.n_sales LOOP
            v_date := m.month_start
                      + floor(random() * extract(day FROM (m.month_start + interval '1 month - 1 day')))::int;

            -- weighted agent pick among agents allowed on that date
            SELECT sum(weight) INTO v_total_w
            FROM agent_weight
            WHERE NOT (agent_code = 'A11' AND v_date < date '2025-09-01')
              AND NOT (agent_code = 'A12' AND v_date >= date '2025-07-01');

            v_r := random() * v_total_w;
            v_acc := 0;
            FOR ag IN
                SELECT id, weight FROM agent_weight
                WHERE NOT (agent_code = 'A11' AND v_date < date '2025-09-01')
                  AND NOT (agent_code = 'A12' AND v_date >= date '2025-07-01')
                ORDER BY id
            LOOP
                v_acc := v_acc + ag.weight;
                v_agent := ag.id;
                EXIT WHEN v_r < v_acc;
            END LOOP;

            v_prop_cursor := v_prop_cursor + 1;
            SELECT id, listing_price INTO v_prop FROM prop_order WHERE rn = v_prop_cursor;

            -- recent deals are more often still pending
            v_r := random();
            IF v_date >= date '2026-09-01' THEN
                v_status := CASE WHEN v_r < 0.55 THEN 'completed' WHEN v_r < 0.90 THEN 'pending' ELSE 'cancelled' END;
            ELSE
                v_status := CASE WHEN v_r < 0.88 THEN 'completed' WHEN v_r < 0.92 THEN 'pending' ELSE 'cancelled' END;
            END IF;

            -- final price: 6% under to 2% over the listing price
            v_price := round(v_prop.listing_price * (0.94 + random() * 0.08)::numeric, -3);
            -- commission: 2.0% .. 3.0%
            v_rate  := 0.020 + floor(random() * 3)::numeric * 0.005;

            INSERT INTO public.sales (property_id, agent_id, customer_id, sale_date, sale_price,
                                      commission_amount, status, created_at)
            VALUES (v_prop.id, v_agent, 1 + floor(random() * 300)::int, v_date, v_price,
                    round(v_price * v_rate, 2), v_status, v_date + time '12:00');
        END LOOP;
    END LOOP;
END
$$;

-- Property status follows its sale: completed -> sold, pending -> reserved.
UPDATE public.properties p
   SET status = CASE s.status WHEN 'completed' THEN 'sold' WHEN 'pending' THEN 'reserved' ELSE 'available' END
  FROM public.sales s
 WHERE s.property_id = p.id;

-- ---------------------------------------------------------------------
-- Model prices (D8) — PLACEHOLDERS. Replace names and prices with the
-- real models and the provider's current prices (USD per 1M tokens).
-- The model name must match exactly what n8n writes in audit_log.model.
-- ---------------------------------------------------------------------
INSERT INTO ops.model_prices (model, usd_per_1m_input, usd_per_1m_output) VALUES
    ('CHANGE_ME_fast_model',      0, 0),   -- P-CLASSIFY, P-INSIGHT, P-RAG
    ('CHANGE_ME_strong_model',    0, 0),   -- P-SQL, P-SQL-FIX
    ('CHANGE_ME_embedding_model', 0, 0)    -- Gemini embeddings
ON CONFLICT (model) DO NOTHING;

COMMIT;

-- =====================================================================
-- EXPECTED ANSWERS for the eval set (contract 12)
-- These are hand-written SQL on the raw tables, NOT through the AI.
-- Run them after seeding and copy the numbers into eval/eval_set.csv.
-- Definitions (contract 6.3): revenue = SUM(sale_price) of completed sales;
-- deal = completed sale; periods are half-open [start, end).
-- =====================================================================

-- E1. Revenue and deals per calendar quarter
SELECT extract(year FROM sale_date)::int AS year,
       extract(quarter FROM sale_date)::int AS quarter,
       count(*) AS deals,
       sum(sale_price) AS revenue_egp,
       round(sum(sale_price) / count(*), 2) AS avg_deal_value_egp
FROM public.sales
WHERE status = 'completed'
GROUP BY 1, 2
ORDER BY 1, 2;

-- E2. Total revenue in Q2 2026 (the demo question)
SELECT sum(sale_price) AS revenue_q2_2026_egp
FROM public.sales
WHERE status = 'completed'
  AND sale_date >= date '2026-04-01' AND sale_date < date '2026-07-01';

-- E3. Top agents by revenue (all time)
SELECT a.agent_code, a.team, count(*) AS deals, sum(s.sale_price) AS revenue_egp,
       sum(s.commission_amount) AS commission_egp
FROM public.sales s
JOIN public.agents a ON a.id = s.agent_id
WHERE s.status = 'completed'
GROUP BY a.agent_code, a.team
ORDER BY revenue_egp DESC;

-- E4. Revenue per city in 2025
SELECT p.city, count(*) AS deals, sum(s.sale_price) AS revenue_egp
FROM public.sales s
JOIN public.properties p ON p.id = s.property_id
WHERE s.status = 'completed'
  AND s.sale_date >= date '2025-01-01' AND s.sale_date < date '2026-01-01'
GROUP BY p.city
ORDER BY revenue_egp DESC;

-- E5. Revenue per property type (all time)
SELECT p.property_type, count(*) AS deals, sum(s.sale_price) AS revenue_egp
FROM public.sales s
JOIN public.properties p ON p.id = s.property_id
WHERE s.status = 'completed'
GROUP BY p.property_type
ORDER BY revenue_egp DESC;

-- E6. Empty period check: February 2026 must return 0 rows / NULL revenue
SELECT count(*) AS sales_in_feb_2026, sum(sale_price) AS revenue
FROM public.sales
WHERE sale_date >= date '2026-02-01' AND sale_date < date '2026-03-01';

-- E7. Sales count per status (all statuses must appear)
SELECT status, count(*) FROM public.sales GROUP BY status ORDER BY status;
