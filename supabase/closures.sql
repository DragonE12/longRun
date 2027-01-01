-- Shared reports of blocked roads and paths, for Longrun.
-- Run supabase/reviews.sql first. Then paste all of this into Supabase > SQL Editor and click Run (safe to run again).
-- The table can't be read or changed directly. The functions below never say who reported something.

create table if not exists public.road_reports (
  id bigint generated always as identity primary key,
  user_id uuid not null references auth.users on delete cascade,
  lat float8 not null, lon float8 not null, -- the middle of the blocked stretch
  line json not null, -- the stretch itself, a few points like [[37.21,-121.80],[37.22,-121.81]]
  why smallint not null default 0, -- what it is: the place in WHYB in index.html (7: other)
  note text, -- their own words for "other". Others see them only once an admin approved them
  note_ok boolean not null default false,
  closed boolean not null, -- true: blocked. false: someone says it's open
  created_at timestamptz not null default now());
create index if not exists road_reports_place on public.road_reports (lat, lon);
create index if not exists road_reports_person on public.road_reports (user_id);
alter table public.road_reports enable row level security;
revoke all on public.road_reports from public, anon, authenticated;

-- blocked stretches in one area from the last 14 days: where, the day, and how many people say it's blocked (bad) or open (ok) within about 90 m.
-- why and note: the newest answer there, with a note only once it's approved
create or replace function public.closures_near(p_s float8, p_w float8, p_n float8, p_e float8) returns json language sql stable security definer set search_path = '' as $$
  select coalesce(json_agg(x), '[]'::json) from (
    select r.line, r.created_at::date as at, v.bad, v.ok, v.why, v.note
    from public.road_reports r cross join lateral (
      select count(distinct o.user_id) filter (where o.closed) as bad, count(distinct o.user_id) filter (where not o.closed) as ok,
        (array_agg(o.why order by o.created_at desc) filter (where o.closed and o.why > 0 and (o.why < 7 or o.note_ok)))[1] as why, (array_agg(case when o.note_ok then o.note end order by o.created_at desc) filter (where o.closed and o.why > 0 and (o.why < 7 or o.note_ok)))[1] as note
      from public.road_reports o
      where o.lat between r.lat - 0.0008 and r.lat + 0.0008 and abs(o.lon - r.lon) * cos(radians(r.lat)) < 0.0008 and o.created_at > now() - interval '14 days') v
    where r.closed and p_n - p_s between 0 and 2 and p_e - p_w between 0 and 4 and r.lat between p_s and p_n and r.lon between p_w and p_e and r.created_at > now() - interval '14 days'
    order by r.created_at desc limit 300) x $$;

-- p_line: 2 to 8 points along the blocked stretch. p_why and p_note: what it is. p_closed null takes the person's own report there back. One report per person per place
create or replace function public.closure_report(p_line json, p_closed boolean, p_why int default 0, p_note text default null) returns void language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); q json; a float8; b float8; a0 float8; b0 float8; l json[] := '{}'; n int; y int := coalesce(p_why, 0); t text;
begin
  if me is null then raise exception 'Sign in to warn other runners.'; end if;
  if p_line is null or json_typeof(p_line) <> 'array' or json_array_length(p_line) not between 2 and 8 then raise exception 'That road can''t be reported.'; end if;
  if y not between 0 and 7 then raise exception 'That road can''t be reported.'; end if;
  if y = 7 and p_closed then t := nullif(left(btrim(regexp_replace(coalesce(p_note, ''), '[[:space:][:cntrl:]]+', ' ', 'g')), 80), ''); end if;
  for q in select value from json_array_elements(p_line) loop
    if json_typeof(q) <> 'array' or json_array_length(q) <> 2 or json_typeof(q->0) <> 'number' or json_typeof(q->1) <> 'number' then raise exception 'That road can''t be reported.'; end if;
    a := round((q->>0)::numeric, 5); b := round((q->>1)::numeric, 5); a0 := coalesce(a0, a); b0 := coalesce(b0, b);
    -- at most about 1 km from end to end
    if abs(a) > 85 or abs(b) > 180 or abs(a - a0) > 0.01 or abs(b - b0) * cos(radians(a)) > 0.01 then raise exception 'That road can''t be reported.'; end if;
    l := l || json_build_array(a, b);
  end loop;
  n := array_length(l, 1); a := ((l[(n + 1) / 2]->>0)::float8 + (l[n / 2 + 1]->>0)::float8) / 2; b := ((l[(n + 1) / 2]->>1)::float8 + (l[n / 2 + 1]->>1)::float8) / 2;
  perform pg_advisory_xact_lock(hashtext(me::text));
  delete from public.road_reports where user_id = me and abs(lat - a) < 0.0008 and abs(lon - b) * cos(radians(a)) < 0.0008;
  if p_closed is null then return; end if;
  if (select count(*) from public.road_reports where user_id = me and created_at > now() - interval '1 day') >= 20 then raise exception 'That''s a lot of reports for one day. Please try again tomorrow.'; end if;
  insert into public.road_reports (user_id, lat, lon, line, closed, why, note) values (me, a, b, array_to_json(l), p_closed, case when p_closed then y else 0 end, t);
end $$;

-- the person's own reports, for "Download my data" and "Delete my data". "Delete my account" removes them too ("on delete cascade")
create or replace function public.closures_mine() returns json language sql stable security definer set search_path = '' as $$
  select coalesce(json_agg(json_build_object('line', line, 'blocked', closed, 'why', why, 'note', note, 'at', created_at)), '[]'::json) from public.road_reports where user_id = auth.uid() $$;
create or replace function public.closures_delete_mine() returns void language sql security definer set search_path = '' as $$
  delete from public.road_reports where user_id = auth.uid() $$;

-- for admins (see reviews.sql): words waiting to be checked. Everyone else gets null. Rejected words are removed, and the report itself stays
create or replace function public.closures_queue() returns json language sql stable security definer set search_path = '' as $$
  select case when public.trail_is_admin() then coalesce((select json_agg(x) from (select id, note, lat, lon from public.road_reports
    where note is not null and not note_ok and created_at > now() - interval '14 days' order by created_at limit 50) x), '[]'::json) end $$;
create or replace function public.closures_moderate(p_id bigint, p_ok boolean) returns void language plpgsql security definer set search_path = '' as $$
begin
  if not public.trail_is_admin() then raise exception 'Only an admin can do that.'; end if;
  if p_ok then update public.road_reports set note_ok = true where id = p_id; else update public.road_reports set note = null where id = p_id; end if;
end $$;

revoke all on function public.closures_queue(), public.closures_moderate(bigint, boolean) from public, anon, authenticated;
grant execute on function public.closures_queue(), public.closures_moderate(bigint, boolean) to authenticated;
revoke all on function public.closures_near(float8, float8, float8, float8), public.closure_report(json, boolean, int, text), public.closures_mine(), public.closures_delete_mine() from public, anon, authenticated;
grant execute on function public.closures_near(float8, float8, float8, float8) to anon, authenticated;
grant execute on function public.closure_report(json, boolean, int, text), public.closures_mine(), public.closures_delete_mine() to authenticated;
notify pgrst, 'reload schema';
