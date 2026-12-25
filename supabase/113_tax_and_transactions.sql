-- 113 · Transaksi (Personal) and Cukai (Business) (Wan, 25 Dec 2026: "add tax segment, update tax ... for enterprise and individual for
-- 2027 from LHDN, add personal segment other than ws regulab and valorith ... list out all transaction there").
--
-- semasa_transactions: one row for each time money really moved, read from Wan's e-mail or typed in the page. business_id null =
-- personal, as in semasa_receipts and semasa_subscriptions. `relief` ties a payment to one tax relief (web/src/lib/tax.js RELIEFS).
-- semasa_tax_years: one row a year of assessment, holding what only Wan can say (salary, PCB, reliefs he will claim, papers ready).
--
-- PRIVATE MONEY DATA: uploader-only RLS, nothing for anon, no public RPC reads either table. This file has no seed: the repo is
-- public, so rows are loaded straight into the database and never written here.
--
-- SAFE IN A SHARED PROJECT (KPI): two semasa_ tables. Run once; re-running changes nothing.

create table if not exists public.semasa_transactions (
  id              uuid primary key default gen_random_uuid(),
  tx_date         date        not null,
  direction       text        not null default 'out',             -- in | out | transfer (between Wan's own accounts: never summed)
  merchant        text        not null,
  description     text        not null default '',
  amount          numeric(12,2) not null,
  currency        text        not null default 'MYR',
  amount_myr      numeric(12,2),                                   -- what the bank took for a foreign payment, only when known
  category        text        not null default 'lain',
  method          text        not null default '',
  account_last4   text        not null default '',
  reference       text        not null default '',
  business_id     text        references public.semasa_businesses (id) on delete set null,   -- null = personal
  relief          text        not null default '',                 -- a code in web/src/lib/tax.js RELIEFS, or 'business' for an expense
  subscription_id uuid        references public.semasa_subscriptions (id) on delete set null,
  billing_doc_id  uuid        references public.semasa_billing_docs (id) on delete set null, -- the invoice already counts this money
  source          text        not null default 'manual',           -- manual | email
  mailbox         text        not null default '',
  source_ref      text,                                            -- the e-mail's id: the same mail is never loaded twice
  needs_check     boolean     not null default false,
  notes           text        not null default '',
  created_by      uuid        references auth.users (id) on delete set null,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),
  constraint semasa_transactions_direction_check check (direction in ('in', 'out', 'transfer')),
  constraint semasa_transactions_amount_check check (amount >= 0),
  constraint semasa_transactions_last4_check check (account_last4 ~ '^[0-9]{0,4}$'),
  constraint semasa_transactions_source_key unique (source_ref)
);
create index if not exists semasa_transactions_date_idx on public.semasa_transactions (tx_date desc);
create index if not exists semasa_transactions_business_idx on public.semasa_transactions (business_id);
create index if not exists semasa_transactions_subscription_idx on public.semasa_transactions (subscription_id);
create index if not exists semasa_transactions_billing_doc_idx on public.semasa_transactions (billing_doc_id);

create table if not exists public.semasa_tax_years (
  year        int  primary key check (year between 2020 and 2100),  -- the year of assessment
  data        jsonb not null default '{}'::jsonb,
  updated_at  timestamptz not null default now()
);

do $$
declare t text;
begin
  foreach t in array array['semasa_transactions', 'semasa_tax_years'] loop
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
select (select count(*) from pg_tables where schemaname = 'public' and tablename in ('semasa_transactions', 'semasa_tax_years') and rowsecurity) as tables_ok,
       (select count(*) from pg_policies where tablename in ('semasa_transactions', 'semasa_tax_years')) as policies_ok,
       (select count(*) from information_schema.role_table_grants where table_name in ('semasa_transactions', 'semasa_tax_years') and grantee = 'anon') as anon_grants;
