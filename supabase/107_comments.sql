-- 107: comments under ws.regulab's own posts and the reply waiting for Wan (Wan, 23 Dec 2026: "buat balasan Threads").
--
-- The worker (backend/semasa/comment_replies.py) reads new comments through Zernio, writes a draft reply and shows both to Wan on
-- Telegram. Nothing is posted until he taps Send: `sent` is written only after that tap and Zernio's own answer.
-- One new table; service role only, because it holds other people's names and words. Safe to run again.
create table if not exists public.semasa_comments (
  id          bigint generated always as identity primary key,
  channel     text not null default 'threads',
  account_id  text not null,
  comment_id  text not null unique,                       -- Zernio's own id of the comment: a comment is read once
  external_post text,                                     -- the post's id on the platform
  post_id     uuid references public.semasa_posts (id) on delete set null,
  post_url    text,
  post_text   text,
  author      text,
  body        text not null,
  url         text,
  commented_at timestamptz,
  kind        text,                                       -- question, lead, praise, comment, spam
  draft       text,
  draft_no    int not null default 0,                     -- the version a Send button belongs to: an old card cannot send new words
  based_on    text,                                       -- what the draft rests on, shown to Wan
  problem     text,                                       -- why there is no draft, or why it was not sent
  attempts    int not null default 0,
  status      text not null default 'new' check (status in ('new', 'waiting', 'sending', 'sent', 'skipped')),
  told_at     timestamptz,
  answered_at timestamptz,
  reply_id    text,
  created_at  timestamptz not null default now()
);
create index if not exists semasa_comments_todo on public.semasa_comments (status, id);
alter table public.semasa_comments enable row level security;
revoke all on public.semasa_comments from anon, authenticated;
