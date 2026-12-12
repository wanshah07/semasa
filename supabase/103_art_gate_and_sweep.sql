-- Semasa · the 12 Dec 2026 bug sweep · run ONCE. Idempotent.
--
-- 1. NO APPROVAL WHILE THE ARTWORK IS STILL BEING DRAWN. Two posts (22 and 24 Dec, 19:00) were approved while their carousel
--    job was still drawing. The worker adds finished art to a DRAFT only (so nothing Wan has not seen is ever published), so
--    their pictures were never attached, and the publisher refused both as "words only". The page and Telegram now say so
--    before the click; this is the same rule in the database, for every path: a draft with a picture job of its own still
--    pending or processing cannot become approved. An Unsplash search waiting for a pick is not a drawing and does not count.
-- 2. A TAP LEFT `working` BY A RUN THAT DIED is given back after 15 minutes (backend/semasa/telegram_bot.py release_stale);
--    `claimed_at` is when a run took it.
-- 3. semasa_clock_floor() is the clock's own helper. It was callable with the public key, and a call writes the `clock.floor`
--    log row that makes the real clock skip its wake for 30 minutes. Only the database's own roles may run it now.

create or replace function public.semasa_posts_art_gate() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if new.status = 'approved' and old.status = 'draft' and exists (
       select 1 from public.media_generations m
        where m.post_id = new.id and m.status in ('pending', 'processing') and coalesce(m.provider, '') <> 'unsplash') then
    raise exception 'semasa: gambar post ini masih dilukis. Tunggu sehingga siap, kemudian luluskan. / This post''s artwork is still being drawn. Wait until it is ready, then approve.'
      using errcode = 'P0001';
  end if;
  return new;
end $$;
revoke execute on function public.semasa_posts_art_gate() from public, anon, authenticated;

drop trigger if exists semasa_posts_art_gate on public.semasa_posts;
create trigger semasa_posts_art_gate before update of status on public.semasa_posts
  for each row execute function public.semasa_posts_art_gate();

alter table public.semasa_telegram_inbox add column if not exists claimed_at timestamptz;

revoke execute on function public.semasa_clock_floor() from public, anon, authenticated;
