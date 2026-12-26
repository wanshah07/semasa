-- 116 · Renewals, and the cash forecast's own numbers (Wan, 26 Dec 2026: the renewals tracker and the cash forecast, "Build").
--
-- semasa_renewals: one row for each thing that runs out: road tax, insurance, a licence, a business registration, a domain, a certificate,
-- a passport, or a client's notification. `remind_days` are the days before it when the morning report speaks up; `told` is what it has
-- said already. `subscription_id` ties it to its bill on Langganan, so its cost is counted there and paying the bill renews it.
-- semasa_planner may now hold `cash`: the balance Wan typed, his salary, usual spending, the least he wants to hold.
--
-- PRIVATE: uploader-only RLS, nothing for anon. No seed: the repo is public. Two semasa_ tables only. Re-running changes nothing.

create table if not exists public.semasa_renewals (
  id              uuid primary key default gen_random_uuid(),
  title           text    not null,
  kind            text    not null default 'other',                -- vehicle | insurance | licence | business | domain | certificate | document | other
  expires_on      date    not null,
  cycle_months    int     not null default 12,                     -- 0 = it is not renewed, it only ends
  remind_days     int[]   not null default '{60,30,7}',
  cost            numeric(12,2),                                    -- what the next renewal costs, when known
  business_id     text    references public.semasa_businesses (id) on delete set null,        -- null = personal
  client_id       uuid    references public.semasa_clients (id) on delete set null,           -- a client's own renewal, watched for them
  subscription_id uuid    references public.semasa_subscriptions (id) on delete set null,
  needs_check     boolean not null default false,                  -- the date was worked out, not read off the paper
  reference       text    not null default '',
  url             text    not null default '',
  notes           text    not null default '',
  status          text    not null default 'active',               -- active | ended
  told            text[]  not null default '{}',
  history         jsonb   not null default '[]'::jsonb,             -- [{on, from, to}]
  created_by      uuid    references auth.users (id) on delete set null,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),
  constraint semasa_renewals_title_check check (length(btrim(title)) between 1 and 200),
  constraint semasa_renewals_kind_check check (kind in ('vehicle', 'insurance', 'licence', 'business', 'domain', 'certificate', 'document', 'other')),
  constraint semasa_renewals_status_check check (status in ('active', 'ended')),
  constraint semasa_renewals_cycle_check check (cycle_months between 0 and 240),
  constraint semasa_renewals_cost_check check (cost is null or cost >= 0)
);
create index if not exists semasa_renewals_expires_idx      on public.semasa_renewals (expires_on) where status = 'active';
create index if not exists semasa_renewals_business_idx     on public.semasa_renewals (business_id);
create index if not exists semasa_renewals_client_idx       on public.semasa_renewals (client_id);
create index if not exists semasa_renewals_subscription_idx on public.semasa_renewals (subscription_id);
create index if not exists semasa_renewals_created_by_idx   on public.semasa_renewals (created_by);

drop trigger if exists semasa_renewals_set_updated_at on public.semasa_renewals;
create trigger semasa_renewals_set_updated_at before update on public.semasa_renewals for each row execute function public.semasa_set_updated_at();
alter table public.semasa_renewals enable row level security;
revoke all on public.semasa_renewals from anon;
grant select, insert, update, delete on public.semasa_renewals to authenticated;
grant all on public.semasa_renewals to service_role;
drop policy if exists "uploaders read"   on public.semasa_renewals;
drop policy if exists "uploaders insert" on public.semasa_renewals;
drop policy if exists "uploaders update" on public.semasa_renewals;
drop policy if exists "uploaders delete" on public.semasa_renewals;
create policy "uploaders read"   on public.semasa_renewals for select to authenticated using ((select public.semasa_is_uploader()));
create policy "uploaders insert" on public.semasa_renewals for insert to authenticated with check ((select public.semasa_is_uploader()));
create policy "uploaders update" on public.semasa_renewals for update to authenticated using ((select public.semasa_is_uploader())) with check ((select public.semasa_is_uploader()));
create policy "uploaders delete" on public.semasa_renewals for delete to authenticated using ((select public.semasa_is_uploader()));

alter table public.semasa_planner drop constraint if exists semasa_planner_key_check;
alter table public.semasa_planner add constraint semasa_planner_key_check check (key in ('goals', 'budget', 'feed', 'digest', 'cash'));

-- Check (should print true | 4 | 0):
select (select rowsecurity from pg_tables where schemaname = 'public' and tablename = 'semasa_renewals') as rls,
       (select count(*) from pg_policies where tablename = 'semasa_renewals') as policies_ok,
       (select count(*) from information_schema.role_table_grants where table_name = 'semasa_renewals' and grantee = 'anon') as anon_grants;
