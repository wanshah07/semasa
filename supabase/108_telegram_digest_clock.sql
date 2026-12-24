-- Semasa · the clock wakes the Telegram bot when a status report is due · run ONCE in the SQL editor. Idempotent.
--
-- Wan, 24 Dec 2026: "Fix Telegram report". The report at 08:00 and 20:00 (settings.telegram_digest, sent by
-- backend/semasa/telegram_talk.py send_digest) went out only when some Telegram run happened to start within 3 hours of its
-- hour. The only run nobody has to trigger is GitHub's own two-hourly schedule, which is best effort: on 24 Dec it started
-- nothing between 03:48 and noon MYT, so the 08:00 report never came.
--
-- Every 10 minutes the clock now reads the SAVED hours, not fixed ones (Wan can change them by telling the bot), and wakes the
-- Telegram workflow when an hour has come in the last 60 minutes and its report is not marked sent today. The bot marks it before
-- sending, so a report still goes out once; until it is marked, the next tick tries again. No hour due, or nobody linked: no run.

create or replace function public.semasa_clock_digest(p_now timestamptz default now()) returns text
language plpgsql security definer set search_path = public as $$
declare
  v       jsonb;
  v_here  timestamp := p_now at time zone 'Asia/Kuala_Lumpur';
  v_today text := to_char(v_here, 'YYYY-MM-DD');
  v_due   boolean;
begin
  if not exists (select 1 from public.semasa_telegram_link) then
    return 'not linked';
  end if;
  select value into v from public.semasa_settings where key = 'telegram_digest';
  -- the same default as DIGEST_TIMES in telegram_talk.py; an empty list is Wan's "stop the report" and stays empty
  if v is null or jsonb_typeof(v) <> 'object' or not v ? 'times' then
    v := jsonb_build_object('times', '["08:00", "20:00"]'::jsonb, 'sent',
                            case when jsonb_typeof(v) = 'object' then v -> 'sent' end);
  end if;
  if jsonb_typeof(v -> 'times') <> 'array' then
    return 'no hours set';
  end if;
  select exists (
    select 1 from jsonb_array_elements_text(v -> 'times') t
     where (v -> 'sent' ->> t) is distinct from v_today
       -- a CASE, because SQL may test conditions joined by "and" in any order and a malformed hour must never reach the cast
       and case when t ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'
                then v_here - (v_today || ' ' || t)::timestamp between interval '0' and interval '60 minutes'
                else false end
  ) into v_due;
  if not v_due then
    return 'nothing due';
  end if;
  return public.semasa_clock_dispatch('telegram');
end $$;

revoke execute on function public.semasa_clock_digest(timestamptz) from public, anon, authenticated;

-- cron.schedule with an existing job name replaces that job, so this file can be run again safely.
select cron.schedule('semasa_digest', '*/10 * * * *', $$select public.semasa_clock_digest()$$);

-- Check (one row, active):
--   select jobname, schedule, active from cron.job where jobname = 'semasa_digest';
-- Stop it:
--   select cron.unschedule('semasa_digest');
