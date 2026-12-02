-- =====================================================================
-- NEXORA — 002: core business tables
-- Contract: v1.4.1, section 6.1
-- Customers hold PII and are NEVER reachable by the AI roles.
-- =====================================================================

CREATE TABLE IF NOT EXISTS public.properties (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    property_code  text          NOT NULL UNIQUE,
    city           text          NOT NULL,
    district       text          NOT NULL,
    property_type  text          NOT NULL,
    area_sqm       numeric(10,2) NOT NULL CHECK (area_sqm > 0),
    listing_price  numeric(14,2) NOT NULL CHECK (listing_price >= 0),   -- EGP
    status         text          NOT NULL DEFAULT 'available'
                   CHECK (status IN ('available', 'reserved', 'sold')),
    created_at     timestamptz   NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.agents (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    agent_code  text    NOT NULL UNIQUE,     -- no personal names (contract 6.1)
    team        text    NOT NULL,
    hire_date   date    NOT NULL,
    active      boolean NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS public.customers (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_name  text        NOT NULL,     -- PII
    phone          text,                     -- PII
    email          text,                     -- PII
    created_at     timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE public.customers IS 'PII. Forbidden for every NEXORA AI role (contract 6.1, guardrail G2).';

CREATE TABLE IF NOT EXISTS public.sales (
    id                 bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    property_id        bigint        NOT NULL REFERENCES public.properties(id),
    agent_id           bigint        NOT NULL REFERENCES public.agents(id),
    customer_id        bigint        NOT NULL REFERENCES public.customers(id),
    sale_date          date          NOT NULL,
    sale_price         numeric(14,2) NOT NULL CHECK (sale_price > 0),        -- EGP
    commission_amount  numeric(14,2) NOT NULL CHECK (commission_amount >= 0), -- EGP
    status             text          NOT NULL
                       CHECK (status IN ('completed', 'pending', 'cancelled')),
    created_at         timestamptz   NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS sales_sale_date_idx   ON public.sales (sale_date);
CREATE INDEX IF NOT EXISTS sales_status_idx      ON public.sales (status);
CREATE INDEX IF NOT EXISTS sales_property_id_idx ON public.sales (property_id);
CREATE INDEX IF NOT EXISTS sales_agent_id_idx    ON public.sales (agent_id);
CREATE INDEX IF NOT EXISTS sales_customer_id_idx ON public.sales (customer_id);
