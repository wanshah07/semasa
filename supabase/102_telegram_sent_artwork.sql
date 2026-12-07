-- A draft announced to Telegram without its carousel or single card (the image maker was down, 6 Dec 2026) was never sent
-- again when its pictures were drawn. `artwork` is the number of pictures the message carried: 0 = announced bare and to be
-- sent again once its artwork exists (art_guard.resend_with_artwork), null = a row from before this column (taken as fine).
alter table public.semasa_telegram_sent add column if not exists artwork integer;

update public.semasa_telegram_sent s set artwork = 0
 where s.message_id is not null and s.artwork is null
   and exists (select 1 from public.semasa_posts p where p.id = s.post_id and p.status in ('draft', 'approved'))
   and not exists (select 1 from public.semasa_posts p
                   join public.media_generations m on m.id = any (p.media_ids)
                  where p.id = s.post_id and m.status = 'done'
                    and (m.generated_media_url is not null
                         or jsonb_array_length(coalesce(m.meta -> 'slide_urls', '[]'::jsonb)) > 0));
