-- 106: the fact checker's result on a post, and a reminder that was rightly not sent (Wan, 23 Dec 2026: "Build the fact checker (but
-- give me option to approve with risk) and invoice reminder check").
--
-- semasa_posts.fact_check (backend/semasa/fact_check.py):
--   {key, at, read: whole|part|none, checked, model, second, items: [{words, verdict, level: risk|note, why, quote}],
--    accepted: [{words, by, at}]}
-- `accepted` is Wan's own "approve with risk": the page or his Telegram tap writes it, the worker never does. The approval gate is
-- unchanged: a post is approved only with hard_flags = 0, and an accepted statement is no longer a hard flag.
-- A column is added and one check constraint is widened; no row is read or changed.
alter table public.semasa_posts add column if not exists fact_check jsonb;

alter table public.semasa_billing_outbox drop constraint if exists semasa_billing_outbox_status_check;
alter table public.semasa_billing_outbox add constraint semasa_billing_outbox_status_check
  check (status in ('pending', 'working', 'sent', 'error', 'skipped'));
