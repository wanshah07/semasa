-- 109: people who ask in public for something ws.regulab does (Wan, 25 Dec 2026: "scrape any post that ask/search service related
-- to ws regulab services and send notify to telegram to reply that post").
--
-- backend/semasa/leads.py puts public posts here, judges each one once, and sends the buyers to Wan on Telegram with a reply to copy.
-- Nothing is ever posted by Semasa. A post that is not a lead keeps only its address, and every row is deleted after 45 days.
-- One new table; service role only, because it holds other people's names and words. Safe to run again.
create table if not exists public.semasa_leads (
  id          bigint generated always as identity primary key,
  platform    text not null,
  url         text not null unique,                       -- a post is judged once
  author      text,
  body        text not null,
  posted_at   timestamptz,
  need        text,                                       -- the service, a key of leads.SERVICES
  sure        text,                                       -- high: asks outright; medium
  wants       text,
  lang        text,
  draft       text,
  draft_no    int not null default 0,
  based_on    text,
  attempts    int not null default 0,
  -- new: not judged; not: not a lead; waiting: with Wan; done: he replied; no: he said it is not a lead; old: not answered
  status      text not null default 'new' check (status in ('new', 'not', 'waiting', 'done', 'no', 'old')),
  told_at     timestamptz,
  answered_at timestamptz,
  created_at  timestamptz not null default now()
);
create index if not exists semasa_leads_todo on public.semasa_leads (status, id);
alter table public.semasa_leads enable row level security;
revoke all on public.semasa_leads from anon, authenticated;
