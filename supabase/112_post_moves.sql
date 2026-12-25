-- 112 · Move an approved or scheduled post to another slot without a new approval (Wan, 25 Dec 2026: "Fix it and start trial").
--
-- The two-week trial of three posts a day needs about ninety posts to change slot, and most of them are already in Zernio's queue.
-- A pull-back (076) sends a post to DRAFT, which is right for an edit and wrong for this: the words Wan approved do not change.
-- So a row here may carry `to_date` and `to_slot`: backend/semasa/pullback.py takes the Zernio copy out, writes the new position and
-- leaves the post approved, and the publisher queues it again.
--
-- THE PAGE CANNOT ASK FOR THIS: its insert policy refuses a row with a slot, so from a browser the only ways to move a post are still
-- the ones the gates allow. A whole plan is inserted in one go, so such a row does not wake the worker by itself (ninety rows
-- would be ninety runs): the workflow is started once by hand, or by its hourly schedule.
--
-- SAFE IN A SHARED PROJECT (KPI): one semasa_ table. Run once; re-running changes nothing.

alter table public.semasa_post_pullbacks add column if not exists to_date date;
alter table public.semasa_post_pullbacks add column if not exists to_slot text;
alter table public.semasa_post_pullbacks drop constraint if exists semasa_post_pullbacks_to_pair;
alter table public.semasa_post_pullbacks add constraint semasa_post_pullbacks_to_pair
  check ((to_date is null) = (to_slot is null) and (to_slot is null or to_slot ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'));

drop policy if exists "semasa pullbacks: uploaders ask" on public.semasa_post_pullbacks;
create policy "semasa pullbacks: uploaders ask" on public.semasa_post_pullbacks
  for insert to authenticated
  with check (public.semasa_is_uploader() and state = 'pending' and to_date is null and to_slot is null);

drop trigger if exists semasa_post_pullbacks_notify on public.semasa_post_pullbacks;
create trigger semasa_post_pullbacks_notify after insert on public.semasa_post_pullbacks
  for each row when (new.to_date is null) execute function public.semasa_notify_post_pull_back();

-- Check (should print 2 | 1 | 1):
select (select count(*) from information_schema.columns where table_name = 'semasa_post_pullbacks' and column_name in ('to_date', 'to_slot')) as cols,
       (select count(*) from pg_policies where tablename = 'semasa_post_pullbacks' and with_check like '%to_date IS NULL%') as page_cannot,
       (select count(*) from pg_trigger where tgname = 'semasa_post_pullbacks_notify' and tgqual is not null) as quiet;
