-- Emails you when trail photos are waiting or a post was hidden after reports. Run supabase/reviews.sql first.
-- Before running this, add two secrets in Supabase > Integrations > Vault (never put the key in this file):
--   resend_key    your Resend API key
--   alert_email   the email address of your Resend account
-- Then paste all of this into the SQL Editor and click Run (safe to run again). It sends one test email right away.

create extension if not exists pg_net;
create extension if not exists pg_cron;

create table if not exists public.trail_alerts (id int primary key check (id = 1), since timestamptz not null, before timestamptz, request bigint);
alter table public.trail_alerts enable row level security;
revoke all on public.trail_alerts from public, anon, authenticated;
insert into public.trail_alerts (id, since) values (1, '2000-01-01') on conflict do nothing;

create or replace function public.trail_send(p_subject text, p_text text) returns bigint language plpgsql set search_path = '' as $$
declare k text; e text;
begin
  select trim(decrypted_secret) into k from vault.decrypted_secrets where name = 'resend_key';
  select trim(decrypted_secret) into e from vault.decrypted_secrets where name = 'alert_email';
  if coalesce(k, '') = '' or coalesce(e, '') = '' then raise exception 'Add the secrets resend_key and alert_email in Integrations > Vault first.'; end if;
  return net.http_post(url := 'https://api.resend.com/emails', headers := jsonb_build_object('Authorization', 'Bearer ' || k, 'Content-Type', 'application/json'),
    body := jsonb_build_object('from', 'Longrun <onboarding@resend.dev>', 'to', jsonb_build_array(e), 'subject', p_subject, 'text', p_text));
end $$;

-- runs every 15 minutes: one email covering everything new since the last one, and nothing if there is nothing new
create or replace function public.trail_alert() returns void language plpgsql set search_path = '' as $$
declare a public.trail_alerts; t timestamptz := clock_timestamp(); photos int; posts int; places text; msg text := '';
begin
  select * into a from public.trail_alerts where id = 1 for update;
  -- the last email was refused or never arrived at Resend: count those posts again
  if a.request is not null and exists (select 1 from net._http_response where id = a.request and (status_code is null or status_code >= 300)) then a.since := a.before; end if;
  select count(*), string_agg(distinct trail_name, ', ') into photos, places from public.trail_photos p where not approved and created_at > a.since and public.trail_reported('photo:' || id) = 0;
  select count(*) into posts from (select target from public.trail_reports group by target having sum(weight) between 3 and 99 and max(created_at) > a.since) x;
  if photos + posts = 0 then return; end if;
  if photos > 0 then msg := photos || case when photos = 1 then ' new photo is' else ' new photos are' end || ' waiting for approval (' || left(places, 300) || ').' || E'\n'; end if;
  if posts > 0 then msg := msg || posts || case when posts = 1 then ' post was' else ' posts were' end || ' hidden after several people reported ' || case when posts = 1 then 'it.' else 'them.' end || E'\n'; end if;
  a.request := public.trail_send('Longrun: ' || (photos + posts) || ' to check', msg || E'\nOpen Longrun, click your picture and go to Posts to check:\nhttps://longrun.ethanwong12.workers.dev/');
  update public.trail_alerts set before = a.since, since = t, request = a.request where id = 1;
end $$;
revoke all on function public.trail_send(text, text), public.trail_alert() from public, anon, authenticated;

select cron.schedule('trail-alerts', '*/15 * * * *', 'select public.trail_alert()');
select public.trail_send('Longrun alerts are on', 'This is a test. You will get an email like this when a trail photo is waiting for approval.') as test_email_sent;
