-- Semasa · Canva renders the house carousels (Wan, 16 Dec 2026: "can semasa render and use template in canva and auto export to
-- queue in semasa?" / "Canva renders it") · run ONCE. Idempotent.
--
-- The worker (backend/semasa/canva_render.py) fills Wan's Canva Brand Templates through the Canva Connect API, has Canva export
-- the pages and queues them like any carousel. Canva's sign-in is a refresh token that changes on EVERY use (Canva rotates it),
-- so it cannot live in a GitHub secret: it lives here, in one row only the service role can read, and the worker writes the new
-- one back each time. The one-time sign-in is the edge function supabase/functions/canva-oauth (Wan opens its link once).
--
-- semasa_canva_auth   the single sign-in row (id = 1): refresh token, the short-lived access token and when it ends.
-- semasa_canva_oauth  the PKCE verifier for a sign-in that is under way, by its state; a row older than 15 minutes is dead.
-- Neither table has a policy: the page and the public key read nothing; the service role (worker, edge function) bypasses RLS.

create table if not exists public.semasa_canva_auth (
  id int primary key default 1 check (id = 1),
  refresh_token text not null,
  access_token text,
  expires_at timestamptz,
  scope text,
  connected_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
alter table public.semasa_canva_auth enable row level security;
revoke all on public.semasa_canva_auth from anon, authenticated;

create table if not exists public.semasa_canva_oauth (
  state text primary key,
  verifier text not null,
  created_at timestamptz not null default now()
);
alter table public.semasa_canva_oauth enable row level security;
revoke all on public.semasa_canva_oauth from anon, authenticated;

-- off until Wan has connected Canva and says go; the worker also needs the sign-in row and the client id/secret
insert into public.semasa_settings (key, value)
values ('canva_render', '{"enabled": false}'::jsonb)
on conflict (key) do nothing;
