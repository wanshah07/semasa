-- 118 · the lead finder rests at night. Needs 109, 110 and 111. Safe to run again. 111 run again later puts the old hours back.
--
-- Cards go out 08:00 to 22:59 Malaysia time only (leads.HOURS), but the clock woke the finder every 30 minutes all night too:
-- 16 of 48 runs a day, about four Actions minutes each, for cards that waited until morning anyway. By day nothing changes: every 30
-- minutes from 07:05 to 22:35, so what was asked overnight is ready at 08:00. Two night runs stay (01:05 and 04:05), so an
-- overnight question is still read before newer posts push it off the search page.
do $$
begin
  perform cron.schedule('semasa_leads', '5,35 23,0-14 * * *', $cmd$select public.semasa_clock_dispatch('leads_due')$cmd$);
  perform cron.schedule('semasa_leads_night', '5 17,20 * * *', $cmd$select public.semasa_clock_dispatch('leads_due')$cmd$);
exception when others then
  raise notice 'semasa: the leads night hours were not set (%): it goes on every 30 minutes', sqlerrm;
end $$;

-- Check:  select jobname, schedule, active from cron.job where jobname like 'semasa_leads%';
-- Back to every 30 minutes day and night: run 111 again, then  select cron.unschedule('semasa_leads_night');
