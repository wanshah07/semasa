-- 119 · Suppliers (Wan, 27 Dec 2026: his client, supplier and budget files, "analyze, read and complete the system").
--
-- semasa_suppliers: who Wan buys from or may buy from: laboratories, OEM, packaging, pest control, trainers, raw material.
-- semasa_supplier_docs: a quotation or an invoice FROM a supplier. `paid` is what Wan has paid on an invoice; the balance is amount - paid.
-- `needs_check` = the papers and the bank do not agree yet: the balance is shown and never counted as owed.
-- The money itself is in semasa_transactions, once. Nothing here is ever added to a total of money out.
--
-- PRIVATE: uploader-only RLS, nothing for anon. No seed: the repo is public. Two semasa_ tables only. Re-running changes nothing.

create table if not exists public.semasa_suppliers (
  id          uuid primary key default gen_random_uuid(),
  name        text   not null,
  supplies    text   not null default '',
  contact     text   not null default '',
  phone       text   not null default '',
  email       text   not null default '',
  url         text   not null default '',
  books       text[] not null default '{}',                    -- the businesses that use it; empty = not used yet
  tags        text[] not null default '{}',
  status      text   not null default 'active',                -- active | offer (not bought from yet) | past
  notes       text   not null default '',
  created_by  uuid   references auth.users (id) on delete set null,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  constraint semasa_suppliers_name_check check (length(btrim(name)) between 1 and 200),
  constraint semasa_suppliers_status_check check (status in ('active', 'offer', 'past'))
);
create unique index if not exists semasa_suppliers_name_key on public.semasa_suppliers (lower(btrim(name)));
create index if not exists semasa_suppliers_created_by_idx on public.semasa_suppliers (created_by);

create table if not exists public.semasa_supplier_docs (
  id           uuid primary key default gen_random_uuid(),
  supplier_id  uuid references public.semasa_suppliers (id) on delete cascade,
  kind         text not null default 'invoice',                -- quotation | invoice
  number       text not null default '',
  doc_date     date,
  due_date     date,
  item         text not null default '',
  amount       numeric(12,2),                                   -- null = the paper has no price
  paid         numeric(12,2) not null default 0,
  currency     text not null default 'MYR',
  status       text not null default 'open',                    -- quotation: open | accepted | declined · invoice: open | paid | void
  business_id  text references public.semasa_businesses (id) on delete set null,
  client_id    uuid references public.semasa_clients (id) on delete set null,   -- bought for this client's job
  needs_check  boolean not null default false,
  notes        text not null default '',
  created_by   uuid references auth.users (id) on delete set null,
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now(),
  constraint semasa_supplier_docs_kind_check check (kind in ('quotation', 'invoice')),
  constraint semasa_supplier_docs_status_check check ((kind = 'quotation' and status in ('open', 'accepted', 'declined')) or (kind = 'invoice' and status in ('open', 'paid', 'void'))),
  constraint semasa_supplier_docs_amount_check check ((amount is null or amount >= 0) and paid >= 0)
);
create index if not exists semasa_supplier_docs_supplier_idx   on public.semasa_supplier_docs (supplier_id);
create index if not exists semasa_supplier_docs_business_idx   on public.semasa_supplier_docs (business_id);
create index if not exists semasa_supplier_docs_client_idx     on public.semasa_supplier_docs (client_id);
create index if not exists semasa_supplier_docs_created_by_idx on public.semasa_supplier_docs (created_by);

do $$
declare t text;
begin
  foreach t in array array['semasa_suppliers', 'semasa_supplier_docs'] loop
    execute format('drop trigger if exists %I on public.%I', t || '_set_updated_at', t);
    execute format('create trigger %I before update on public.%I for each row execute function public.semasa_set_updated_at()', t || '_set_updated_at', t);
    execute format('alter table public.%I enable row level security', t);
    execute format('drop policy if exists "uploaders read" on public.%I', t);
    execute format('create policy "uploaders read" on public.%I for select to authenticated using ((select public.semasa_is_uploader()))', t);
    execute format('drop policy if exists "uploaders insert" on public.%I', t);
    execute format('create policy "uploaders insert" on public.%I for insert to authenticated with check ((select public.semasa_is_uploader()))', t);
    execute format('drop policy if exists "uploaders update" on public.%I', t);
    execute format('create policy "uploaders update" on public.%I for update to authenticated using ((select public.semasa_is_uploader())) with check ((select public.semasa_is_uploader()))', t);
    execute format('drop policy if exists "uploaders delete" on public.%I', t);
    execute format('create policy "uploaders delete" on public.%I for delete to authenticated using ((select public.semasa_is_uploader()))', t);
    execute format('revoke all on public.%I from anon', t);
    execute format('grant select, insert, update, delete on public.%I to authenticated', t);
    execute format('grant all on public.%I to service_role', t);
  end loop;
end $$;

-- Check (should print 2 | 8 | 0):
select (select count(*) from pg_tables where schemaname = 'public' and tablename in ('semasa_suppliers', 'semasa_supplier_docs') and rowsecurity) as tables_ok,
       (select count(*) from pg_policies where tablename in ('semasa_suppliers', 'semasa_supplier_docs')) as policies_ok,
       (select count(*) from information_schema.role_table_grants where table_name in ('semasa_suppliers', 'semasa_supplier_docs') and grantee = 'anon') as anon_grants;
