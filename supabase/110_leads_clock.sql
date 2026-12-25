-- 110 · the lead finder keeps its hours (Wan, 25 Dec 2026).
-- Its first scheduled run, 08:20 MYT on 25 Dec, had not started 50 minutes later: GitHub starts a schedule late or skips it. Like
-- the publisher (009) and the sources (024) it is woken by Supabase's clock now; leads.yml keeps GitHub's schedule as the spare.
-- A second run the same hour costs nothing twice: a post is judged once and a card is sent once (semasa_leads.told_at).
-- Needs 009_clock.sql. cron.schedule with an existing job name replaces that job, so this can be run again.
do $$
begin
  perform cron.schedule('semasa_leads', '20 0,4,8,12 * * *', $cmd$select public.semasa_clock_dispatch('leads_due')$cmd$);
exception when others then
  raise notice 'semasa: the leads clock job was not scheduled (%): the GitHub schedule still runs it', sqlerrm;
end $$;

-- Check:  select jobname, schedule, active from cron.job where jobname = 'semasa_leads';
-- Stop:   select cron.unschedule('semasa_leads');
