-- 111 · the lead finder every 30 minutes, with Wan's own words and points (Wan, 25 Dec 2026: "to scrape prospect do every 30 mins
-- and allow me to key points or you can add auto"). Needs 109 and 110. Safe to run again: his words are never overwritten.
alter table public.semasa_leads add column if not exists word text;            -- the search word that found the post

-- his row, made here because the page may change a setting but not add one. The worker keeps its own record in `leads`.
insert into public.semasa_settings (key, value)
values ('lead_words', '{"words": [], "off": [], "points": "", "reply": "", "auto": true}'::jsonb)
on conflict (key) do nothing;

do $$
begin
  perform cron.schedule('semasa_leads', '5,35 * * * *', $cmd$select public.semasa_clock_dispatch('leads_due')$cmd$);
exception when others then
  raise notice 'semasa: the leads clock job was not scheduled (%): the GitHub schedule still runs it four times a day', sqlerrm;
end $$;

-- Check:  select jobname, schedule, active from cron.job where jobname = 'semasa_leads';
-- Back to four times a day: run 110 again.
