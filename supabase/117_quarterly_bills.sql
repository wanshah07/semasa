-- 117 · Langganan: a bill every three months (Wan, 26 Dec 2026). Adds "quarterly" to the cycles of 030. Re-running changes nothing.
alter table public.semasa_subscriptions drop constraint if exists semasa_subscriptions_cycle_check;
alter table public.semasa_subscriptions add constraint semasa_subscriptions_cycle_check
  check (cycle in ('daily', 'weekly', 'monthly', 'quarterly', 'yearly', 'one_time'));

-- Check (should print true):
select pg_get_constraintdef(oid) like '%quarterly%' as ok from pg_constraint where conname = 'semasa_subscriptions_cycle_check';
