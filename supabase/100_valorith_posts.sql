-- Semasa · Valorith posts (Wan, 1 Dec 2026: "buatkan untuk wangian"): a saved Wangian design, sent to Valorith's Instagram on a
-- moment Wan chooses, after his Approve. Run ONCE in the SQL editor, after 001-099. Idempotent: safe to run again.
--
-- SAFE IN A SHARED PROJECT (KPI): it creates ONE table (semasa_valorith_posts) with its own policies, gate and trigger. No other
-- app's table, policy or function is read or changed.
--
-- The flow: Wan keeps a design (014) and presses "Hantar ke Valorith": a row is born `writing`; the worker writes the caption
-- (Bahasa Malaysia santai, only the claims listed on the perfume) and it becomes `draft`; Wan edits it, picks the moment and
-- Approves; the publisher hands it to Zernio's Valorith Instagram account at that moment (`scheduled`, then `posted`, or `failed`).
-- TikTok is not offered: Zernio's TikTok takes a film only.
--
-- THE GATE IS THE DATABASE'S, as for posts (005): `approved` is written only by a person's click (approved_by / approved_at are
-- stamped here from the session), an approved row whose caption, picture or moment changes goes back to draft, and the page can
-- never write scheduled / posted / failed or the Zernio id: those belong to the publisher (service_role, where auth.uid() is null).

create table if not exists public.semasa_valorith_posts (
  id            uuid primary key default gen_random_uuid(),
  fragrance_id  uuid        references public.semasa_fragrances (id) on delete set null,
  job_id        uuid,                                           -- the Wangian design (media_generations.id) it came from
  picture_url   text        not null,
  alt           text        not null default '',
  caption       text        not null default '',
  platform      text        not null default 'instagram',
  status        text        not null default 'writing',
  due_at        timestamptz,                                    -- the moment Wan chose at Approve
  approved_by   uuid        references auth.users (id) on delete set null,
  approved_at   timestamptz,
  zernio_id     text,
  published     jsonb       not null default '{}'::jsonb,       -- {id, at, status}
  error         text,
  created_by    uuid        references auth.users (id) on delete set null,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now(),
  constraint semasa_valorith_posts_platform_check check (platform in ('instagram')),
  constraint semasa_valorith_posts_status_check
    check (status in ('writing', 'draft', 'approved', 'scheduled', 'posted', 'failed', 'cancelled')),
  constraint semasa_valorith_posts_approve_ready
    check (status <> 'approved' or (length(btrim(caption)) > 0 and due_at is not null))
);

create index if not exists semasa_valorith_posts_status_idx on public.semasa_valorith_posts (status, due_at);

drop trigger if exists semasa_valorith_posts_set_updated_at on public.semasa_valorith_posts;
create trigger semasa_valorith_posts_set_updated_at before update on public.semasa_valorith_posts
  for each row execute function public.semasa_set_updated_at();

create or replace function public.semasa_valorith_gate() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if auth.uid() is null then
    return new;                       -- service_role / SQL editor: the worker and the publisher themselves
  end if;
  if tg_op = 'INSERT' then
    if new.status <> 'writing' then
      raise exception 'semasa: a Valorith post starts as writing';
    end if;
    new.approved_by := null; new.approved_at := null; new.zernio_id := null;
    new.published := '{}'::jsonb; new.error := null; new.caption := '';
    return new;
  end if;
  if new.status in ('scheduled', 'posted', 'failed') and new.status is distinct from old.status then
    raise exception 'semasa: only the publisher sets %', new.status;
  end if;
  if old.status in ('scheduled', 'posted') and new.status is distinct from old.status then
    raise exception 'semasa: a % post cannot be moved back from the page', old.status;
  end if;
  new.zernio_id := old.zernio_id; new.published := old.published;
  if new.status = 'approved' and old.status is distinct from 'approved' then
    new.approved_by := auth.uid(); new.approved_at := now(); new.error := null;
  elsif new.status = 'approved' and (new.caption is distinct from old.caption or new.picture_url is distinct from old.picture_url
        or new.due_at is distinct from old.due_at or new.platform is distinct from old.platform) then
    new.status := 'draft'; new.approved_by := null; new.approved_at := null;
  elsif new.status <> 'approved' then
    new.approved_by := null; new.approved_at := null;
  else
    new.approved_by := old.approved_by; new.approved_at := old.approved_at;
  end if;
  return new;
end $$;

drop trigger if exists semasa_valorith_gate on public.semasa_valorith_posts;
create trigger semasa_valorith_gate before insert or update on public.semasa_valorith_posts
  for each row execute function public.semasa_valorith_gate();

alter table public.semasa_valorith_posts enable row level security;
drop policy if exists "semasa valorith posts: uploaders read" on public.semasa_valorith_posts;
create policy "semasa valorith posts: uploaders read" on public.semasa_valorith_posts
  for select to authenticated using (public.semasa_is_uploader());
drop policy if exists "semasa valorith posts: uploaders insert" on public.semasa_valorith_posts;
create policy "semasa valorith posts: uploaders insert" on public.semasa_valorith_posts
  for insert to authenticated with check (public.semasa_is_uploader() and created_by = auth.uid());
drop policy if exists "semasa valorith posts: uploaders update" on public.semasa_valorith_posts;
create policy "semasa valorith posts: uploaders update" on public.semasa_valorith_posts
  for update to authenticated using (public.semasa_is_uploader())
  with check (public.semasa_is_uploader() and status in ('writing', 'draft', 'approved', 'cancelled'));
drop policy if exists "semasa valorith posts: uploaders delete unsent" on public.semasa_valorith_posts;
create policy "semasa valorith posts: uploaders delete unsent" on public.semasa_valorith_posts
  for delete to authenticated using (public.semasa_is_uploader() and status in ('writing', 'draft', 'failed', 'cancelled'));
revoke all on public.semasa_valorith_posts from anon;
grant select, insert, update, delete on public.semasa_valorith_posts to authenticated;
