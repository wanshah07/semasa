-- Semasa · a ONE-TIME key starts the Canva sign-in (16 Dec 2026) · run ONCE. Idempotent.
--
-- The first version of supabase/functions/canva-oauth took a key derived from the Canva client secret, printed by a workflow in
-- the run's summary. wanshah07/semasa is a PUBLIC repo, so that summary is public, and a key that never changes lets anyone who
-- read it connect THEIR Canva in place of Wan's. Now a session mints a random key, stores only its SHA-256 here and gives Wan the
-- link in a private chat; the function deletes the row as it uses it, and a row older than 30 minutes is dead.
--
--   insert into public.semasa_canva_start (key_hash) values (encode(sha256(convert_to('<key>', 'utf8')), 'hex'));
--
-- No policy: only the service role (the edge function, a session's SQL) reads or writes it.

create table if not exists public.semasa_canva_start (
  key_hash text primary key,
  created_at timestamptz not null default now()
);
alter table public.semasa_canva_start enable row level security;
revoke all on public.semasa_canva_start from anon, authenticated;
