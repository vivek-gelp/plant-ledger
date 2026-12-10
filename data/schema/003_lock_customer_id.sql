-- A row never moves to another customer. Upserts (including Supabase REST merge-duplicates, which
-- updates every column it is sent) may change anything else, but not customer_id. The publish job
-- already refuses a plant owned by another customer; this makes the database hold the rule itself.
-- Safe to run more than once. Tested by data/schema/test_schema.py.
create or replace function public.keep_customer_id() returns trigger
  language plpgsql set search_path = public as $$
begin
  if new.customer_id is distinct from old.customer_id then
    raise exception 'customer_id cannot change on %', tg_table_name;
  end if;
  return new;
end $$;

do $$ declare t text; begin
  foreach t in array array['customer_members','plants','ledger_daily','repair_list','wash_plan',
                           'curtailment_claims','dsm_reconciliation','runs'] loop
    execute format('drop trigger if exists keep_customer_id on %I', t);
    execute format('create trigger keep_customer_id before update on %I for each row execute function public.keep_customer_id()', t);
  end loop;
end $$;
