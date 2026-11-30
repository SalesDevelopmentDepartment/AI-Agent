CREATE ROLE hp_engine LOGIN PASSWORD '<<PASS>>';

GRANT USAGE ON SCHEMA core TO hp_engine;
GRANT SELECT ON core.fact_sales, core.dim_item, core.dim_store,
               core.fact_inventory_daily, core.fact_promo_item TO hp_engine;

CREATE POLICY rls_hp_engine ON core.fact_sales FOR SELECT TO hp_engine USING (true);
CREATE POLICY rls_hp_engine ON core.dim_store FOR SELECT TO hp_engine USING (true);
CREATE POLICY rls_hp_engine ON core.fact_inventory_daily FOR SELECT TO hp_engine USING (true);
CREATE POLICY rls_hp_engine ON core.fact_promo_item FOR SELECT TO hp_engine USING (true);

GRANT USAGE, CREATE ON SCHEMA ml_stg TO hp_engine;
GRANT TEMPORARY ON DATABASE "PEPI_AI" TO hp_engine;

GRANT SELECT, INSERT, UPDATE ON public.dim_member TO hp_engine;

GRANT USAGE ON SCHEMA ml_stg TO sdd_pepito, analis_ro;

SELECT has_table_privilege('hp_engine','core.fact_sales','SELECT')      AS read_sales,
       has_schema_privilege('hp_engine','ml_stg','CREATE')             AS create_ml_stg,
       has_table_privilege('hp_engine','public.dim_member','INSERT')   AS write_dim_member,
       (SELECT count(*) FROM pg_policies WHERE policyname = 'rls_hp_engine' AND 'hp_engine' = ANY(roles)) AS rls_policies;
