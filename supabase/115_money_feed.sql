-- 115 · Transactions every night, bills that tick themselves, reminders on Telegram (Wan, 26 Dec 2026: "Build the first three").
--
-- semasa_plans gains three columns: `remind` (the bot sends this task at its hour), `reminded_on` (the day it was last sent, so it never
-- comes twice) and `bill_id` (this reminder is about a bill: paying it closes the reminder). RLS is the table's own (114).
-- Two clock jobs: `semasa_money` at 06:50 MYT, before the 08:00 report (money.yml, backend/semasa/money_feed.py), and `semasa_reminders`
-- every five minutes, which wakes the Telegram worker only when a reminder is due.
-- The mailboxes, names and addresses are in settings.transactions, never here: the repo is public. Re-running changes nothing.

alter table public.semasa_plans add column if not exists remind      boolean not null default false;
alter table public.semasa_plans add column if not exists reminded_on date;
alter table public.semasa_plans add column if not exists bill_id     uuid references public.semasa_subscriptions (id) on delete set null;
create index if not exists semasa_plans_bill_idx   on public.semasa_plans (bill_id);
create index if not exists semasa_plans_remind_idx on public.semasa_plans (start_date) where remind;

-- Only whether to wake: telegram_money.ping decides again, claims the reminder and sends it. Waking for nothing costs a run, no message.
create or replace function public.semasa_clock_reminders(p_now timestamptz default now()) returns text
language plpgsql security definer set search_path = public as $$
declare
  v_here  timestamp := p_now at time zone 'Asia/Kuala_Lumpur';
  v_today date := v_here::date;
begin
  if not exists (select 1 from public.semasa_telegram_link) then
    return 'not linked';
  end if;
  if not exists (
    select 1 from public.semasa_plans p
     where p.remind and p.at_time <> '' and p.start_date <= v_today
       and p.reminded_on is distinct from v_today
       and not (v_today = any (p.done_on))
       and v_here - (v_today::text || ' ' || p.at_time)::timestamp between interval '0' and interval '60 minutes'
       and case p.repeat
             when ''        then p.start_date = v_today
             when 'weekly'  then (v_today - p.start_date) % 7 = 0
             when 'monthly' then v_today = (p.start_date + make_interval(months => (extract(year from v_today)::int - extract(year from p.start_date)::int) * 12
                                              + extract(month from v_today)::int - extract(month from p.start_date)::int))::date
             when 'yearly'  then v_today = (p.start_date + make_interval(years => extract(year from v_today)::int - extract(year from p.start_date)::int))::date
             else false
           end
  ) then
    return 'nothing due';
  end if;
  return public.semasa_clock_dispatch('telegram');
end $$;
revoke execute on function public.semasa_clock_reminders(timestamptz) from public, anon, authenticated;

do $$
begin
  perform cron.schedule('semasa_money',     '50 22 * * *', $cmd$select public.semasa_clock_dispatch('money_due')$cmd$);
  perform cron.schedule('semasa_reminders', '*/5 * * * *', $cmd$select public.semasa_clock_reminders()$cmd$);
exception when others then
  raise notice 'semasa: the money and reminder clock jobs were not scheduled (%)', sqlerrm;
end $$;

-- Check (should print 3 | nothing due | 2):
select (select count(*) from information_schema.columns where table_schema = 'public' and table_name = 'semasa_plans' and column_name in ('remind', 'reminded_on', 'bill_id')) as columns_ok,
       public.semasa_clock_reminders() as reminders,
       (select count(*) from cron.job where jobname in ('semasa_money', 'semasa_reminders') and active) as jobs_ok;
