-- 114 · Perancang, the planner (Wan, 26 Dec 2026: "add auto planner feature same like this into semasa" · "Build stages 1 and 2").
--
-- semasa_plans: what Wan writes himself, a plan (a day or a run of days) or a task. Every other line of the calendar is READ from where it
-- already lives (posts, bills, invoices, projects, CRM, LHDN's dates): supabase/functions/semasa-calendar/planner.js, never copied here.
-- semasa_planner: one row a subject: `goals`, `budget`, `feed` (the private phone calendar link) and `digest` (the key the Telegram
-- worker shows the calendar function). Not semasa_settings, because these are Wan's money and a private link.
-- Bucket semasa-private: where the daily backup waits for a minute on its way to Google Drive (backend/semasa/backup.py). No policy: only
-- the service role reads or writes it.
--
-- PRIVATE: uploader-only RLS, nothing for anon. No seed with real data: the repo is public. Safe in the project shared with KPI: two
-- semasa_ tables, one semasa- bucket and one semasa_ clock job. Re-running changes nothing.

create table if not exists public.semasa_plans (
  id          uuid primary key default gen_random_uuid(),
  kind        text   not null default 'plan',                     -- plan | task
  title       text   not null,
  start_date  date,                                                -- a task may have none: "some day"
  end_date    date,
  at_time     text   not null default '',                          -- "" = all day, else HH:MM (Malaysia)
  repeat      text   not null default '',                          -- "" | weekly | monthly | yearly
  area        text   not null default 'work',                      -- work | personal | family | health
  is_goal     boolean not null default false,                      -- this plan is work for the main goal
  is_private  boolean not null default false,                      -- the phone calendar says only "Sibuk"
  done_on     date[] not null default '{}',                        -- the days it was ticked (a repeating one has many); a task with no date: the day it was done
  notes       text   not null default '',
  created_by  uuid   references auth.users (id) on delete set null,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  constraint semasa_plans_kind_check check (kind in ('plan', 'task')),
  constraint semasa_plans_repeat_check check (repeat in ('', 'weekly', 'monthly', 'yearly')),
  constraint semasa_plans_time_check check (at_time = '' or at_time ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'),
  constraint semasa_plans_title_check check (length(btrim(title)) between 1 and 200),
  constraint semasa_plans_dates_check check ((kind = 'task' or start_date is not null) and (end_date is null or (start_date is not null and end_date >= start_date)))
);
create index if not exists semasa_plans_start_idx on public.semasa_plans (start_date);
create index if not exists semasa_plans_created_by_idx on public.semasa_plans (created_by);

create table if not exists public.semasa_planner (
  key         text primary key check (key in ('goals', 'budget', 'feed', 'digest')),
  value       jsonb not null default '{}'::jsonb,
  updated_at  timestamptz not null default now()
);
-- the worker's key: made here, by the database, and never printed
insert into public.semasa_planner (key, value)
values ('digest', jsonb_build_object('key', replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '')))
on conflict (key) do nothing;

do $$
declare t text;
begin
  foreach t in array array['semasa_plans', 'semasa_planner'] loop
    execute format('drop trigger if exists %I on public.%I', t || '_set_updated_at', t);
    execute format('create trigger %I before update on public.%I for each row execute function public.semasa_set_updated_at()', t || '_set_updated_at', t);
    execute format('alter table public.%I enable row level security', t);
    execute format('revoke all on public.%I from anon', t);
    execute format('grant select, insert, update, delete on public.%I to authenticated', t);
    execute format('grant all on public.%I to service_role', t);
  end loop;
  -- the page never needs the worker's key, so it is never offered it
  foreach t in array array['semasa_plans:true', 'semasa_planner:key <> ''digest'''] loop
    execute format('drop policy if exists "uploaders read" on public.%I', split_part(t, ':', 1));
    execute format('create policy "uploaders read" on public.%I for select to authenticated using ((select public.semasa_is_uploader()) and %s)', split_part(t, ':', 1), split_part(t, ':', 2));
    execute format('drop policy if exists "uploaders insert" on public.%I', split_part(t, ':', 1));
    execute format('create policy "uploaders insert" on public.%I for insert to authenticated with check ((select public.semasa_is_uploader()) and %s)', split_part(t, ':', 1), split_part(t, ':', 2));
    execute format('drop policy if exists "uploaders update" on public.%I', split_part(t, ':', 1));
    execute format('create policy "uploaders update" on public.%I for update to authenticated using ((select public.semasa_is_uploader()) and %s) with check ((select public.semasa_is_uploader()) and %s)', split_part(t, ':', 1), split_part(t, ':', 2), split_part(t, ':', 2));
    execute format('drop policy if exists "uploaders delete" on public.%I', split_part(t, ':', 1));
    execute format('create policy "uploaders delete" on public.%I for delete to authenticated using ((select public.semasa_is_uploader()) and %s)', split_part(t, ':', 1), split_part(t, ':', 2));
  end loop;
end $$;

insert into storage.buckets (id, name, public) values ('semasa-private', 'semasa-private', false) on conflict (id) do nothing;

-- the backup keeps its hour, 04:35 MYT (a new job never trusts GitHub's schedule alone: 110). backup.yml keeps GitHub's as the spare and
-- a day already backed up is not done twice
do $$
begin
  perform cron.schedule('semasa_backup', '35 20 * * *', $cmd$select public.semasa_clock_dispatch('backup_due')$cmd$);
exception when others then
  raise notice 'semasa: the backup clock job was not scheduled (%): the GitHub schedule still runs it', sqlerrm;
end $$;

-- Check (should print 2 | 8 | 0 | true):
select (select count(*) from pg_tables where schemaname = 'public' and tablename in ('semasa_plans', 'semasa_planner') and rowsecurity) as tables_ok,
       (select count(*) from pg_policies where tablename in ('semasa_plans', 'semasa_planner')) as policies_ok,
       (select count(*) from information_schema.role_table_grants where table_name in ('semasa_plans', 'semasa_planner') and grantee = 'anon') as anon_grants,
       (select not public from storage.buckets where id = 'semasa-private') as bucket_private;
