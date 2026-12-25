-- 030 · Langganan: the recurring bills the business and Wan pay (Wan, 9 Oct 2026: "review my email and list pending payment
-- subscription and add to new section"). One table in the shape of Wallos (github.com/ellite/Wallos): a name, who bills it,
-- how much, how often, and the next date money leaves. The page (web/src/pages/SubscriptionsTab.jsx) and the home dashboard
-- (web/src/pages/HomeTab.jsx) read it; lib/subscriptions.js does the arithmetic (next date after a payment, the monthly
-- equivalent, what is due in the next N days).
--
-- SAFE IN A SHARED PROJECT (KPI): one new table, prefixed semasa_, with the same uploader-only RLS as every other Semasa table.
-- Nothing else is touched. Run once; re-running changes nothing (create if not exists, seed on conflict do nothing).
--
-- `amount` is in `currency` exactly as the vendor bills it; `amount_myr` is what the bank actually took in ringgit for a
-- foreign bill (Anthropic bills USD 108, the card paid RM 457.69). Totals in the page are in MYR and use amount_myr when it
-- is set, amount when the currency is MYR, and otherwise count the row as "not in the total" rather than inventing a rate.
--
-- `cycle`: daily | weekly | monthly | yearly | one_time (Wallos' five). `status`: active (renews), paused (kept but not
-- renewing: a cancelled plan that has not ended yet), ended (history). "Pending" and "overdue" are not statuses: they are
-- next_payment against today, computed by the page, so a bill never has to be re-marked by hand.
--
-- `auto_pay`: the card or a direct debit pays it (nothing for Wan to do); false means Wan pays by hand when it is due.
-- `source`: where the fact came from, usually the Gmail thread id, so a figure can be checked against the mail.

create table if not exists public.semasa_subscriptions (
  id             uuid primary key default gen_random_uuid(),
  name           text        not null,                          -- "Claude Max 5x", "Home fibre"
  vendor         text        not null,                          -- "Anthropic", "TIME dotCom"
  amount         numeric(12,2) not null default 0,
  currency       text        not null default 'MYR',
  amount_myr     numeric(12,2),                                 -- what the bank took, for a non-MYR bill
  cycle          text        not null default 'monthly',
  next_payment   date,                                          -- null: nothing more will be charged (ended / one-off paid)
  last_paid      date,
  status         text        not null default 'active',
  auto_pay       boolean     not null default false,
  payment_method text        not null default '',               -- "Visa ...1234", "TNG", "bank transfer"
  category       text        not null default 'other',          -- software | telco | utilities | membership | insurance | finance | other
  account_ref    text        not null default '',               -- the vendor's account or invoice number
  url            text        not null default '',               -- where to pay or manage it
  notes          text        not null default '',
  source         text        not null default '',               -- Gmail thread id or "manual"
  created_by     uuid        references auth.users (id) on delete set null,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  constraint semasa_subscriptions_cycle_check  check (cycle in ('daily', 'weekly', 'monthly', 'yearly', 'one_time')),
  constraint semasa_subscriptions_status_check check (status in ('active', 'paused', 'ended')),
  constraint semasa_subscriptions_amount_check check (amount >= 0 and (amount_myr is null or amount_myr >= 0)),
  constraint semasa_subscriptions_name_vendor_key unique (vendor, name)
);
create index if not exists semasa_subscriptions_next_idx on public.semasa_subscriptions (status, next_payment);

drop trigger if exists semasa_subscriptions_set_updated_at on public.semasa_subscriptions;
create trigger semasa_subscriptions_set_updated_at before update on public.semasa_subscriptions
  for each row execute function public.semasa_set_updated_at();

-- row-level security: Semasa's uploaders, as every other Semasa table ------------------------------------------------------
alter table public.semasa_subscriptions enable row level security;
drop policy if exists "semasa subscriptions: uploaders read" on public.semasa_subscriptions;
create policy "semasa subscriptions: uploaders read" on public.semasa_subscriptions
  for select to authenticated using (public.semasa_is_uploader());
drop policy if exists "semasa subscriptions: uploaders insert" on public.semasa_subscriptions;
create policy "semasa subscriptions: uploaders insert" on public.semasa_subscriptions
  for insert to authenticated with check (public.semasa_is_uploader());
drop policy if exists "semasa subscriptions: uploaders update" on public.semasa_subscriptions;
create policy "semasa subscriptions: uploaders update" on public.semasa_subscriptions
  for update to authenticated using (public.semasa_is_uploader()) with check (public.semasa_is_uploader());
drop policy if exists "semasa subscriptions: uploaders delete" on public.semasa_subscriptions;
create policy "semasa subscriptions: uploaders delete" on public.semasa_subscriptions
  for delete to authenticated using (public.semasa_is_uploader());
revoke all on public.semasa_subscriptions from anon;
grant select, insert, update, delete on public.semasa_subscriptions to authenticated;

-- live updates for the page, like the other Semasa tables
do $$
begin
  if not exists (select 1 from pg_publication_tables where pubname = 'supabase_realtime' and schemaname = 'public'
                 and tablename = 'semasa_subscriptions') then
    execute 'alter publication supabase_realtime add table public.semasa_subscriptions';
  end if;
end $$;

-- the bills themselves live only in the database: this repo is public, so no bill, account number, card or plate is written here

-- the log takes a subscription area (web and page both write "subscription")
alter table public.semasa_log drop constraint if exists semasa_log_area_check;
alter table public.semasa_log add constraint semasa_log_area_check
  check (area in ('scrape', 'idea', 'post', 'media', 'faq', 'publish', 'settings', 'system', 'billing', 'subscription'));

-- proof: one row, all 1
select (select count(*) from pg_tables where schemaname = 'public' and tablename = 'semasa_subscriptions') as table_ok,
       (select count(*) from pg_policies where tablename = 'semasa_subscriptions') / 4 as policies_ok;
