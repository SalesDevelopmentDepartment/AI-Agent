BEGIN;

CREATE TABLE IF NOT EXISTS ml_stg.hp_identity_map (
    source_card_no  varchar(40) PRIMARY KEY,
    member_id       varchar(32),
    method          varchar(10) NOT NULL,
    first_date_key  integer NOT NULL,
    last_date_key   integer NOT NULL,
    refreshed_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_hp_identity_member ON ml_stg.hp_identity_map (member_id);

CREATE OR REPLACE PROCEDURE ml_stg.sp_hp_refresh_identity_map(p_from integer, p_to integer)
LANGUAGE plpgsql SECURITY INVOKER AS $$
BEGIN
    WITH src AS (
        SELECT trim(card_no) AS card, min(date_key) AS d0, max(date_key) AS d1
        FROM core.fact_sales
        WHERE date_key BETWEEN p_from AND p_to AND nullif(trim(card_no), '') IS NOT NULL
        GROUP BY trim(card_no)
    ), res AS (
        SELECT s.card, s.d0, s.d1,
               coalesce(m1.member_id, m2.member_id) AS member_id,
               CASE WHEN m1.member_id IS NOT NULL THEN 'card'
                    WHEN m2.member_id IS NOT NULL THEN 'phone' ELSE 'unresolved' END AS method
        FROM src s
        LEFT JOIN public.dim_member m1 ON m1.member_id = s.card
        LEFT JOIN LATERAL (SELECT member_id FROM public.dim_member m
                           WHERE m1.member_id IS NULL AND m.mobile_no_norm = public.fn_norm_phone(s.card)
                           ORDER BY m.is_active DESC, m.source_updated_at DESC NULLS LAST LIMIT 1) m2 ON true
    )
    INSERT INTO ml_stg.hp_identity_map AS t (source_card_no, member_id, method, first_date_key, last_date_key)
    SELECT card, member_id, method, d0, d1 FROM res
    ON CONFLICT (source_card_no) DO UPDATE SET
        member_id = EXCLUDED.member_id, method = EXCLUDED.method,
        first_date_key = least(t.first_date_key, EXCLUDED.first_date_key),
        last_date_key = greatest(t.last_date_key, EXCLUDED.last_date_key), refreshed_at = now();
END;
$$;

CREATE TABLE IF NOT EXISTS ml_stg.hp_member_profile (
    member_id         varchar(32) PRIMARY KEY,
    as_of_date        date NOT NULL,
    first_txn_date    date,
    last_txn_date     date,
    home_store_id     smallint,
    trips_90          integer, trips_365 integer,
    net_sales_365     numeric(18,2), contribution_365 numeric(18,2),
    n_departments_365 integer,
    refreshed_at      timestamptz NOT NULL DEFAULT now()
);

CREATE OR REPLACE PROCEDURE ml_stg.sp_hp_refresh_member_profile(p_as_of date)
LANGUAGE plpgsql SECURITY INVOKER AS $$
DECLARE
    k_to   integer := to_char(p_as_of - 1, 'YYYYMMDD')::int;
    k_365  integer := to_char(p_as_of - 365, 'YYYYMMDD')::int;
    k_90   integer := to_char(p_as_of - 90, 'YYYYMMDD')::int;
BEGIN
    TRUNCATE ml_stg.hp_member_profile;
    INSERT INTO ml_stg.hp_member_profile
    WITH _l AS MATERIALIZED (
        SELECT im.member_id, f.date_key, f.store_id, f.bill_no, f.net_value, f.wac_value, i.dept_code
        FROM core.fact_sales f
        JOIN ml_stg.hp_identity_map im ON im.source_card_no = trim(f.card_no) AND im.member_id IS NOT NULL
        JOIN core.dim_item i ON i.item_id = f.item_id
        WHERE f.date_key BETWEEN k_365 AND k_to),
    b AS (SELECT member_id, store_id, bill_no, date_key FROM _l GROUP BY 1,2,3,4),
    hs AS (SELECT DISTINCT ON (member_id) member_id, store_id
           FROM (SELECT member_id, store_id, count(*) n FROM b GROUP BY 1,2) x ORDER BY member_id, n DESC, store_id),
    agg AS (SELECT member_id, sum(net_value) net, sum(net_value - coalesce(wac_value, 0)) contrib,
                   count(DISTINCT dept_code) n_dept FROM _l GROUP BY 1),
    tr AS (SELECT member_id, count(*) trips_365, count(*) FILTER (WHERE date_key >= k_90) trips_90,
                  max(date_key) last_dk FROM b GROUP BY 1),
    fst AS (SELECT member_id, min(first_date_key) d0 FROM ml_stg.hp_identity_map WHERE member_id IS NOT NULL GROUP BY 1)
    SELECT tr.member_id, p_as_of, to_date(fst.d0::text, 'YYYYMMDD'), to_date(tr.last_dk::text, 'YYYYMMDD'),
           hs.store_id, tr.trips_90, tr.trips_365, agg.net, agg.contrib, agg.n_dept, now()
    FROM tr JOIN agg USING (member_id) JOIN hs USING (member_id) LEFT JOIN fst USING (member_id);
END;
$$;

CREATE TABLE IF NOT EXISTS ml_stg.hp_member_division_quarter (
    member_id      varchar(32) NOT NULL,
    division       text        NOT NULL,
    quarter_key    integer     NOT NULL,
    net_sales      numeric(18,2), contribution numeric(18,2), qty numeric(18,3),
    n_bills        integer, n_days integer,
    refreshed_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (member_id, division, quarter_key)
);

CREATE OR REPLACE PROCEDURE ml_stg.sp_hp_refresh_member_division_quarter(p_quarter_key integer)
LANGUAGE plpgsql SECURITY INVOKER AS $$
DECLARE
    y int := p_quarter_key / 10; qn int := p_quarter_key % 10;
    k_from int := (y * 10000) + ((qn - 1) * 3 + 1) * 100 + 1;
    k_to   int := (y * 10000) + (qn * 3) * 100 + 31;
BEGIN
    DELETE FROM ml_stg.hp_member_division_quarter WHERE quarter_key = p_quarter_key;
    INSERT INTO ml_stg.hp_member_division_quarter
    SELECT im.member_id, i.division, p_quarter_key, sum(f.net_value), sum(f.net_value - coalesce(f.wac_value, 0)),
           sum(f.qty_sold), count(DISTINCT (f.store_id, f.bill_no, f.date_key)), count(DISTINCT f.date_key), now()
    FROM core.fact_sales f
    JOIN ml_stg.hp_identity_map im ON im.source_card_no = trim(f.card_no) AND im.member_id IS NOT NULL
    JOIN core.dim_item i ON i.item_id = f.item_id
    WHERE f.date_key BETWEEN k_from AND k_to
    GROUP BY 1, 2;
END;
$$;

CREATE TABLE IF NOT EXISTS ml_stg.hp_experiment_registry (
    experiment_id     text PRIMARY KEY,
    config_json       jsonb NOT NULL,
    config_sha256     text NOT NULL,
    policy_version    text NOT NULL,
    design_type       text NOT NULL,
    category          text NOT NULL,
    t0                date NOT NULL,
    status            text NOT NULL,
    created_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ml_stg.hp_experiment_assignment (
    experiment_id     text NOT NULL REFERENCES ml_stg.hp_experiment_registry(experiment_id),
    account_pid       text NOT NULL,
    unit_pid          text NOT NULL,
    cohort            smallint NOT NULL,
    design_type       text NOT NULL,
    arm               text NOT NULL,
    s_flag            smallint NOT NULL CHECK (s_flag IN (0,1)),
    targeting_score   double precision NOT NULL,
    z_offer           smallint NOT NULL CHECK (z_offer IN (0,1)),
    p_arm             double precision NOT NULL,
    p_offer_given_arm double precision NOT NULL,
    p_offer_given_s   double precision NOT NULL,
    policy_version    text NOT NULL,
    assigned_at       date NOT NULL,
    PRIMARY KEY (experiment_id, account_pid)
);

CREATE TABLE IF NOT EXISTS ml_stg.hp_offer_exposure (
    event_id          bigserial PRIMARY KEY,
    experiment_id     text NOT NULL,
    account_pid       text NOT NULL,
    voucher_id        text NOT NULL,
    event_type        text NOT NULL CHECK (event_type IN ('assigned','delivered','viewed','redeemed','expired','suspended')),
    channel           text NOT NULL,
    event_ts          timestamptz NOT NULL,
    store_code        text,
    units             smallint CHECK (units BETWEEN 0 AND 2),
    redeemed_by_pid   text,
    idempotency_key   text NOT NULL UNIQUE
);
CREATE INDEX IF NOT EXISTS ix_hp_exposure_exp ON ml_stg.hp_offer_exposure (experiment_id, account_pid);

CREATE TABLE IF NOT EXISTS ml_stg.hp_guardrail_log (
    experiment_id text NOT NULL, checked_at timestamptz NOT NULL, guardrail text NOT NULL, scope text,
    value double precision NOT NULL, threshold double precision NOT NULL, breached boolean NOT NULL, action_taken text
);

CREATE TABLE IF NOT EXISTS ml_stg.hp_engine_run (
    run_id        bigserial PRIMARY KEY,
    as_of_date    date NOT NULL,
    action        text NOT NULL,
    summary_json  jsonb NOT NULL,
    state_json    jsonb NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now()
);

GRANT SELECT ON ml_stg.hp_identity_map, ml_stg.hp_member_profile, ml_stg.hp_member_division_quarter,
                ml_stg.hp_experiment_registry, ml_stg.hp_experiment_assignment, ml_stg.hp_offer_exposure,
                ml_stg.hp_guardrail_log, ml_stg.hp_engine_run TO sdd_pepito, analis_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE hp_engine IN SCHEMA ml_stg GRANT SELECT ON TABLES TO sdd_pepito, analis_ro;

ALTER TABLE ml_stg.hp_identity_map OWNER TO hp_engine;
ALTER TABLE ml_stg.hp_member_profile OWNER TO hp_engine;
ALTER TABLE ml_stg.hp_member_division_quarter OWNER TO hp_engine;
ALTER TABLE ml_stg.hp_experiment_registry OWNER TO hp_engine;
ALTER TABLE ml_stg.hp_experiment_assignment OWNER TO hp_engine;
ALTER TABLE ml_stg.hp_offer_exposure OWNER TO hp_engine;
ALTER TABLE ml_stg.hp_guardrail_log OWNER TO hp_engine;
ALTER TABLE ml_stg.hp_engine_run OWNER TO hp_engine;
ALTER PROCEDURE ml_stg.sp_hp_refresh_identity_map(integer, integer) OWNER TO hp_engine;
ALTER PROCEDURE ml_stg.sp_hp_refresh_member_profile(date) OWNER TO hp_engine;
ALTER PROCEDURE ml_stg.sp_hp_refresh_member_division_quarter(integer) OWNER TO hp_engine;

COMMIT;
