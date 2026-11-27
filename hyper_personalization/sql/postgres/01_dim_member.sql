BEGIN;

DROP TABLE IF EXISTS public.dim_member;

CREATE TABLE public.dim_member (
    member_id               varchar(32)  PRIMARY KEY,
    store_code              varchar(20),
    cust_name               varchar(200),
    mobile_no               varchar(32),
    mobile_no_norm          varchar(20),
    email_id                varchar(200),
    birthday_date           date,
    member_status           varchar(8),
    is_active               boolean      NOT NULL DEFAULT true,
    card_tier_id            varchar(20),
    card_tier_name          varchar(50),
    mobile_app_activated    boolean,
    mobile_app_activated_at timestamp,
    marketing_consent       boolean,
    latest_point            numeric(18,2),
    source_created_at       timestamp,
    source_updated_at       timestamp,
    row_hash                char(32)     NOT NULL,
    first_loaded_at         timestamptz  NOT NULL DEFAULT now(),
    updated_at              timestamptz  NOT NULL DEFAULT now()
);

CREATE INDEX ix_dim_member_mobile_norm ON public.dim_member (mobile_no_norm);
CREATE INDEX ix_dim_member_app ON public.dim_member (mobile_app_activated) WHERE mobile_app_activated;

GRANT SELECT ON public.dim_member TO pepireport_web, analis_ro, sdd_pepito;
GRANT SELECT, INSERT, UPDATE ON public.dim_member TO hp_engine;

CREATE TABLE IF NOT EXISTS ml_stg.hp_stg_member_src (
    member_id               varchar(32),
    store_code              varchar(20),
    cust_name               varchar(200),
    mobile_no               varchar(32),
    email_id                varchar(200),
    birthday_date           date,
    member_status           varchar(8),
    card_tier_id            varchar(20),
    card_tier_name          varchar(50),
    mobile_app_activated    boolean,
    mobile_app_activated_at timestamp,
    latest_point            numeric(18,2),
    source_created_at       timestamp,
    source_updated_at       timestamp,
    extracted_at            timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE ml_stg.hp_stg_member_src OWNER TO hp_engine;

CREATE OR REPLACE FUNCTION public.fn_norm_phone(p text) RETURNS varchar(20)
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT CASE
        WHEN d IS NULL OR length(d) < 8 THEN NULL
        WHEN d LIKE '62%' THEN left(d, 20)
        WHEN d LIKE '0%'  THEN left('62' || substr(d, 2), 20)
        WHEN d LIKE '8%'  THEN left('62' || d, 20)
        ELSE left(d, 20)
    END
    FROM (SELECT nullif(regexp_replace(coalesce(p, ''), '\D', '', 'g'), '') AS d) s
$$;

CREATE OR REPLACE PROCEDURE public.sp_refresh_dim_member(p_full_load boolean DEFAULT true)
LANGUAGE plpgsql SECURITY INVOKER AS $$
DECLARE
    v_src bigint; v_ins bigint; v_upd bigint; v_deact bigint := 0;
BEGIN
    SELECT count(*) INTO v_src FROM ml_stg.hp_stg_member_src WHERE nullif(trim(member_id), '') IS NOT NULL;
    IF v_src = 0 THEN
        RAISE EXCEPTION 'hp_stg_member_src kosong: refresh dibatalkan';
    END IF;

    WITH s AS (
        SELECT DISTINCT ON (trim(member_id))
            trim(member_id)                       AS member_id,
            nullif(trim(store_code), '')          AS store_code,
            nullif(trim(cust_name), '')           AS cust_name,
            nullif(trim(mobile_no), '')           AS mobile_no,
            public.fn_norm_phone(mobile_no)       AS mobile_no_norm,
            nullif(trim(email_id), '')            AS email_id,
            birthday_date, member_status, card_tier_id, card_tier_name,
            mobile_app_activated, mobile_app_activated_at, latest_point,
            source_created_at, source_updated_at
        FROM ml_stg.hp_stg_member_src
        WHERE nullif(trim(member_id), '') IS NOT NULL
        ORDER BY trim(member_id), source_updated_at DESC NULLS LAST
    ), _m AS (
        SELECT s.*, md5(concat_ws('|', store_code, cust_name, mobile_no, email_id, birthday_date,
            member_status, card_tier_id, card_tier_name, mobile_app_activated, mobile_app_activated_at,
            latest_point, source_created_at, source_updated_at))::char(32) AS row_hash
        FROM s
    ), up AS (
        INSERT INTO public.dim_member AS d (member_id, store_code, cust_name, mobile_no, mobile_no_norm, email_id,
            birthday_date, member_status, is_active, card_tier_id, card_tier_name, mobile_app_activated,
            mobile_app_activated_at, latest_point, source_created_at, source_updated_at, row_hash)
        SELECT member_id, store_code, cust_name, mobile_no, mobile_no_norm, email_id, birthday_date, member_status,
            true, card_tier_id, card_tier_name, mobile_app_activated, mobile_app_activated_at, latest_point,
            source_created_at, source_updated_at, row_hash
        FROM _m
        ON CONFLICT (member_id) DO UPDATE SET
            store_code = EXCLUDED.store_code, cust_name = EXCLUDED.cust_name, mobile_no = EXCLUDED.mobile_no,
            mobile_no_norm = EXCLUDED.mobile_no_norm, email_id = EXCLUDED.email_id,
            birthday_date = EXCLUDED.birthday_date, member_status = EXCLUDED.member_status, is_active = true,
            card_tier_id = EXCLUDED.card_tier_id, card_tier_name = EXCLUDED.card_tier_name,
            mobile_app_activated = EXCLUDED.mobile_app_activated,
            mobile_app_activated_at = EXCLUDED.mobile_app_activated_at, latest_point = EXCLUDED.latest_point,
            source_created_at = EXCLUDED.source_created_at, source_updated_at = EXCLUDED.source_updated_at,
            row_hash = EXCLUDED.row_hash, updated_at = now()
        WHERE d.row_hash IS DISTINCT FROM EXCLUDED.row_hash OR NOT d.is_active
        RETURNING (xmax = 0) AS inserted
    )
    SELECT count(*) FILTER (WHERE inserted), count(*) FILTER (WHERE NOT inserted) INTO v_ins, v_upd FROM up;

    IF p_full_load THEN
        UPDATE public.dim_member d SET is_active = false, updated_at = now()
        WHERE d.is_active AND NOT EXISTS (SELECT 1 FROM ml_stg.hp_stg_member_src s
                                          WHERE trim(s.member_id) = d.member_id);
        GET DIAGNOSTICS v_deact = ROW_COUNT;
    END IF;

    RAISE NOTICE 'dim_member: source=%, inserted=%, updated=%, deactivated=%', v_src, v_ins, v_upd, v_deact;
END;
$$;

COMMIT;
