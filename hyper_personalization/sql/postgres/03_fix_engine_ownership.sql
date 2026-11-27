BEGIN;

ALTER TABLE ml_stg.hp_identity_map            OWNER TO hp_engine;
ALTER TABLE ml_stg.hp_member_profile          OWNER TO hp_engine;
ALTER TABLE ml_stg.hp_member_division_quarter OWNER TO hp_engine;
ALTER TABLE ml_stg.hp_experiment_registry     OWNER TO hp_engine;
ALTER TABLE ml_stg.hp_experiment_assignment   OWNER TO hp_engine;
ALTER TABLE ml_stg.hp_offer_exposure          OWNER TO hp_engine;
ALTER TABLE ml_stg.hp_guardrail_log           OWNER TO hp_engine;
ALTER TABLE ml_stg.hp_engine_run              OWNER TO hp_engine;

ALTER PROCEDURE ml_stg.sp_hp_refresh_identity_map(integer, integer)    OWNER TO hp_engine;
ALTER PROCEDURE ml_stg.sp_hp_refresh_member_profile(date)              OWNER TO hp_engine;
ALTER PROCEDURE ml_stg.sp_hp_refresh_member_division_quarter(integer)  OWNER TO hp_engine;

GRANT SELECT ON ml_stg.hp_identity_map, ml_stg.hp_member_profile, ml_stg.hp_member_division_quarter,
                ml_stg.hp_experiment_registry, ml_stg.hp_experiment_assignment, ml_stg.hp_offer_exposure,
                ml_stg.hp_guardrail_log, ml_stg.hp_engine_run TO sdd_pepito, analis_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE hp_engine IN SCHEMA ml_stg GRANT SELECT ON TABLES TO sdd_pepito, analis_ro;

COMMIT;

SELECT c.relname,
       pg_get_userbyid(c.relowner)                           AS owner,
       has_table_privilege('hp_engine', c.oid, 'INSERT')     AS engine_write,
       has_table_privilege('sdd_pepito', c.oid, 'SELECT')    AS sdd_read
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'ml_stg' AND c.relname LIKE 'hp\_%' AND c.relkind = 'r'
ORDER BY 1;
