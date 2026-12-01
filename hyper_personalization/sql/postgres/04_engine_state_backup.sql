BEGIN;

CREATE TABLE IF NOT EXISTS ml_stg.hp_engine_file (
    mirror      text NOT NULL,
    path        text NOT NULL,
    content     bytea NOT NULL,
    sha256      char(64) NOT NULL,
    size_bytes  integer NOT NULL,
    updated_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (mirror, path)
);
ALTER TABLE ml_stg.hp_engine_file OWNER TO hp_engine;

REVOKE ALL ON ml_stg.hp_engine_file FROM analis_ro;
GRANT SELECT ON ml_stg.hp_engine_file TO sdd_pepito;

ALTER TABLE ml_stg.hp_engine_file ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS rls_hp_engine_file_ui ON ml_stg.hp_engine_file;
CREATE POLICY rls_hp_engine_file_ui ON ml_stg.hp_engine_file FOR SELECT TO sdd_pepito
    USING (path NOT LIKE '%RESTRICTED%');

COMMIT;

SELECT pg_get_userbyid(c.relowner) AS owner,
       c.relrowsecurity AS rls_on,
       has_table_privilege('hp_engine', 'ml_stg.hp_engine_file', 'INSERT') AS engine_write,
       has_table_privilege('sdd_pepito', 'ml_stg.hp_engine_file', 'SELECT') AS ui_read,
       has_table_privilege('analis_ro', 'ml_stg.hp_engine_file', 'SELECT') AS analyst_read
FROM pg_class c WHERE c.oid = 'ml_stg.hp_engine_file'::regclass;
