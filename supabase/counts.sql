-- Counts for Longrun: how many visits, routes, GPX downloads and so on there were in each hour.
-- Paste all of this into Supabase > SQL Editor and click Run (safe to run again; it keeps what was counted).
-- Only totals are stored: no person, account, address, place or route.

create table if not exists public.site_counts (
  hour timestamptz not null, what text not null, n bigint not null default 0, primary key (hour, what));
alter table public.site_counts enable row level security;
revoke all on public.site_counts from public, anon, authenticated;

-- the app adds to the current hour, like {"visit":1,"routes":3}. Names not listed here are ignored
create or replace function public.count_add(p json) returns void language plpgsql volatile security definer set search_path = '' as $$
begin
  if p is null or json_typeof(p) <> 'object' or length(p::text) > 600 then return; end if;
  insert into public.site_counts as c (hour, what, n)
    select date_trunc('hour', now(), 'UTC'), k, least(50, max(floor(v::numeric))) from (
      select e.key as k, case when json_typeof(e.value) = 'number' and length(e.value::text) < 6 and e.value::text ~ '^[0-9]+$' then e.value::text end as v from json_each(p) e) x
    where v is not null and v::numeric >= 1 and k in ('visit', 'new', 'link', 'routes', 'shuffle', 'compare', 'gpx', 'share', 'save', 'run', 'ran')
    group by k order by k
  on conflict (hour, what) do update set n = least(c.n + excluded.n, 20000); -- someone sending made-up counts can't push an hour past this
end $$;

-- the totals for a stretch of time, only for whoever has the key (this is just its fingerprint; the key can't be worked out from it)
create or replace function public.count_read(p_key text, p_from timestamptz, p_to timestamptz) returns json language plpgsql stable security definer set search_path = '' as $$
begin
  if p_key is null or encode(sha256(convert_to(p_key, 'UTF8')), 'hex') <> 'cfcce34392c9c2c60df66dad42068b17ebc5f12e86ed68d4ae8746edee0f8160' then raise exception 'That key is not right.'; end if;
  if p_from is null or p_to is null or p_to <= p_from or p_to - p_from > interval '800 days' then raise exception 'Choose a shorter time.'; end if;
  return json_build_object('since', (select min(hour) from public.site_counts), 'rows', (select coalesce(json_agg(x order by x.hour, x.what), '[]'::json) from (
    select hour, what, n from public.site_counts where hour >= p_from and hour < p_to
    union all -- new accounts that still exist, as a number
    select date_trunc('hour', created_at, 'UTC'), 'account', count(*) from auth.users where created_at >= p_from and created_at < p_to group by 1) x));
end $$;

revoke all on function public.count_add(json), public.count_read(text, timestamptz, timestamptz) from public, anon, authenticated;
grant execute on function public.count_add(json), public.count_read(text, timestamptz, timestamptz) to anon, authenticated;
notify pgrst, 'reload schema';
