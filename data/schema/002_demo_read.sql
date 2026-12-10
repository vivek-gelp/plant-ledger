-- A customer marked is_demo (the synthetic sample plant) is readable by anyone, so the public
-- preview can show it without a login. Every other customer stays members-only.
-- Safe to run more than once. Tested by data/schema/test_schema.py.
alter table customers add column if not exists is_demo boolean not null default false;

-- security definer so the check can read customers/customer_members without recursing into their own policies
create or replace function public.can_read_customer(cid uuid) returns boolean
  language sql stable security definer set search_path = public as $$
  select exists (select 1 from customers c where c.customer_id = cid and c.is_demo)
      or exists (select 1 from customer_members m where m.customer_id = cid and m.user_id = auth.uid())
$$;
revoke all on function public.can_read_customer(uuid) from public;
grant execute on function public.can_read_customer(uuid) to public;

do $$ declare t text; begin
  foreach t in array array['plants','ledger_daily','repair_list','wash_plan','curtailment_claims','dsm_reconciliation','runs','customers'] loop
    execute format('drop policy if exists %I on %I', t || '_read', t);
    execute format('create policy %I on %I for select using (public.can_read_customer(customer_id))', t || '_read', t);
  end loop;
end $$;
