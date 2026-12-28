-- Shared reports of broken fountains and bathrooms, and "Delete my account", for Longrun.
-- Run supabase/reviews.sql first. Then paste all of this into Supabase > SQL Editor and click Run (safe to run again).
-- The table can't be read or changed directly. The functions below never say who reported something.

create table if not exists public.stop_reports (
  user_id uuid not null references auth.users on delete cascade,
  kind text not null check (kind in ('w', 't')), -- w: water, t: bathroom
  lat float8 not null, lon float8 not null,
  works boolean not null, -- false: it isn't working. true: someone says it does work
  why smallint not null default 0 check (why between 0 and 2), -- 0 broken, 1 closed, 2 not there
  created_at timestamptz not null default now(),
  primary key (user_id, kind, lat, lon));
create index if not exists stop_reports_place on public.stop_reports (lat, lon);
alter table public.stop_reports enable row level security;
revoke all on public.stop_reports from public, anon, authenticated;

-- what people said about the stops in one area in the last 30 days: counts and the latest day, one vote per person per stop
create or replace function public.stops_near(p_s float8, p_w float8, p_n float8, p_e float8) returns json language sql stable security definer set search_path = '' as $$
  select coalesce(json_agg(x), '[]'::json) from (
    select kind as k, lat, lon, count(*) filter (where not works) as bad, count(*) filter (where works) as ok,
      (max(created_at) filter (where not works))::date as bad_at, (max(created_at) filter (where works))::date as ok_at,
      mode() within group (order by why) filter (where not works) as why
    from public.stop_reports
    where p_n - p_s between 0 and 2 and p_e - p_w between 0 and 4 and lat between p_s and p_n and lon between p_w and p_e and created_at > now() - interval '30 days'
    group by kind, lat, lon order by max(created_at) desc limit 500) x $$;

-- p_pts: the spot and any others right beside it, like [[47.68,-122.33]]. p_works null takes the person's own report back
create or replace function public.stop_report(p_kind text, p_pts json, p_works boolean, p_why int default 0) returns void language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); a float8; b float8; q json;
begin
  if me is null then raise exception 'Sign in to warn other runners.'; end if;
  if p_kind is null or p_kind not in ('w', 't') or p_pts is null or json_typeof(p_pts) <> 'array' or json_array_length(p_pts) not between 1 and 8 then raise exception 'That stop can''t be reported.'; end if;
  perform pg_advisory_xact_lock(hashtext(me::text));
  for q in select value from json_array_elements(p_pts) loop
    a := round((q->>0)::numeric, 5); b := round((q->>1)::numeric, 5);
    if a is null or b is null or abs(a) > 90 or abs(b) > 180 then raise exception 'That stop can''t be reported.'; end if;
    delete from public.stop_reports where user_id = me and kind = p_kind and abs(lat - a) < 0.0001 and abs(lon - b) < 0.0001;
    if p_works is not null then
      if (select count(*) from public.stop_reports where user_id = me and created_at > now() - interval '1 day') >= 40 then raise exception 'That''s a lot of reports for one day. Please try again tomorrow.'; end if;
      insert into public.stop_reports (user_id, kind, lat, lon, works, why) values (me, p_kind, a, b, p_works, least(2, greatest(0, coalesce(p_why, 0))));
    end if;
  end loop;
end $$;

-- the person's own reports, for "Download my data" and "Delete my data"
create or replace function public.stops_mine() returns json language sql stable security definer set search_path = '' as $$
  select coalesce(json_agg(json_build_object('kind', case kind when 'w' then 'water' else 'bathroom' end, 'lat', lat, 'lon', lon, 'works', works, 'at', created_at)), '[]'::json) from public.stop_reports where user_id = auth.uid() $$;
create or replace function public.stops_delete_mine() returns void language sql security definer set search_path = '' as $$
  delete from public.stop_reports where user_id = auth.uid() $$;

-- "Delete my account": the sign-in itself. Saved routes, runs, settings, reviews, photo records and reports go with it ("on delete cascade").
-- The app deletes the photo files first, since only the storage service can do that.
create or replace function public.account_delete() returns void language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid();
begin
  if me is null then raise exception 'Sign in first, then delete your account.'; end if;
  if exists (select 1 from storage.objects where bucket_id = 'trail-photos' and public.trail_file_own(name)) then raise exception 'Your photos couldn''t be deleted yet, so your account is still here. Please try again.'; end if;
  delete from public.trail_reports where target like 'review:' || me || ':%'; -- reports about their reviews hold their id
  delete from public.trail_reports r using public.trail_photos p where p.user_id = me and r.target = 'photo:' || p.id;
  delete from auth.users where id = me;
end $$;

revoke all on function public.stops_near(float8, float8, float8, float8), public.stop_report(text, json, boolean, int), public.stops_mine(), public.stops_delete_mine(), public.account_delete() from public, anon, authenticated;
grant execute on function public.stops_near(float8, float8, float8, float8) to anon, authenticated;
grant execute on function public.stop_report(text, json, boolean, int), public.stops_mine(), public.stops_delete_mine(), public.account_delete() to authenticated;
notify pgrst, 'reload schema';
