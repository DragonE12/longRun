-- Public trail reviews and photos for Longrun. Paste all of this into Supabase > SQL Editor and click Run (safe to run again).
-- The tables can't be read or changed directly: everything goes through the functions below, which check who is asking.

create table if not exists public.trail_reviews (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users on delete cascade,
  trail text not null, trail_name text not null, lat float8 not null, lon float8 not null,
  stars smallint not null check (stars between 1 and 5),
  body text not null check (char_length(body) between 1 and 1000),
  author text not null check (char_length(author) between 1 and 30),
  avatar text, hidden boolean not null default false, created_at timestamptz not null default now());
create index if not exists trail_reviews_trail on public.trail_reviews (trail);
create table if not exists public.trail_photos (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users on delete cascade,
  trail text not null, trail_name text not null, lat float8 not null, lon float8 not null,
  path text not null unique, author text not null check (char_length(author) between 1 and 30),
  approved boolean not null default false, created_at timestamptz not null default now());
create index if not exists trail_photos_trail on public.trail_photos (trail);
-- a report on a review counts against that person's review of that trail, so deleting and reposting doesn't reset it
create table if not exists public.trail_reports (
  reporter uuid not null references auth.users on delete cascade, target text not null,
  weight int not null default 1, created_at timestamptz not null default now(), primary key (reporter, target));
create table if not exists public.trail_admins (user_id uuid primary key references auth.users on delete cascade);
-- whose photo file is whose. The file's own name is random, so its address doesn't say who sent it
create table if not exists public.trail_files (name text primary key, user_id uuid not null references auth.users on delete cascade, created_at timestamptz not null default now());
create index if not exists trail_files_user on public.trail_files (user_id);

alter table public.trail_reviews enable row level security;
alter table public.trail_photos enable row level security;
alter table public.trail_reports enable row level security;
alter table public.trail_admins enable row level security;
alter table public.trail_files enable row level security;
revoke all on public.trail_reviews, public.trail_photos, public.trail_reports, public.trail_admins, public.trail_files from public, anon, authenticated;

create or replace function public.trail_is_admin() returns boolean language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.trail_admins where user_id = auth.uid()) $$;
-- same name and within about 20 miles: "Creek Trail" in one city is not "Creek Trail" in another
create or replace function public.trail_near(a float8, b float8, c float8, d float8) returns boolean language sql immutable set search_path = '' as $$
  select abs(a - c) < 0.3 and abs(b - d) * cos(radians(a)) < 0.3 $$;
create or replace function public.trail_reported(p_target text) returns bigint language sql stable security definer set search_path = '' as $$
  select coalesce(sum(weight), 0) from public.trail_reports where target = p_target $$;

create or replace function public.trail_posts(p_trail text, p_lat float8, p_lon float8) returns json language sql stable security definer set search_path = '' as $$
  with r as (select * from public.trail_reviews where trail = lower(trim(p_trail)) and public.trail_near(p_lat, p_lon, lat, lon)),
       p as (select * from public.trail_photos where trail = lower(trim(p_trail)) and public.trail_near(p_lat, p_lon, lat, lon))
  select json_build_object(
    'count', (select count(*) from r where not hidden), 'avg', (select round(avg(stars), 1) from r where not hidden),
    'reviews', coalesce((select json_agg(x) from (select id, stars, body, author, avatar, created_at as at, coalesce(user_id = auth.uid(), false) as mine, hidden
      from r where not hidden or user_id = auth.uid() order by coalesce(user_id = auth.uid(), false) desc, created_at desc limit 50) x), '[]'::json),
    'photos', coalesce((select json_agg(x) from (select id, path, author, coalesce(user_id = auth.uid(), false) as mine, approved
      from p where approved or user_id = auth.uid() order by created_at desc limit 40) x), '[]'::json)) $$;

-- one review per person per trail: posting again changes it
create or replace function public.trail_review(p_trail text, p_lat float8, p_lon float8, p_stars int, p_body text, p_author text, p_avatar text) returns void
language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); old uuid; hide boolean; key text := lower(trim(p_trail));
begin
  if me is null then raise exception 'Sign in to post a review.'; end if;
  if key is null or char_length(key) not between 1 and 150 or p_lat is null or p_lon is null or abs(p_lat) > 90 or abs(p_lon) > 180 then raise exception 'That trail can''t be reviewed.'; end if;
  if p_stars is null or p_stars not between 1 and 5 then raise exception 'Pick 1 to 5 stars.'; end if;
  p_body := trim(p_body); p_author := trim(p_author);
  if coalesce(char_length(p_body), 0) not between 1 and 1000 then raise exception 'Reviews can be up to 1,000 characters.'; end if;
  if coalesce(char_length(p_author), 0) not between 1 and 30 then raise exception 'Names can be up to 30 characters.'; end if;
  -- only Google pictures are shown to others; uploaded ones haven't been checked by anyone
  if p_avatar !~ '^https://lh3\.googleusercontent\.com/[A-Za-z0-9_/=.-]{1,250}$' then p_avatar := null; end if;
  perform pg_advisory_xact_lock(hashtext(me::text));
  hide := public.trail_reported('review:' || me || ':' || key) >= 3;
  select id into old from public.trail_reviews where user_id = me and trail = key and public.trail_near(p_lat, p_lon, lat, lon) limit 1;
  if old is not null then
    update public.trail_reviews set stars = p_stars, body = p_body, author = p_author, avatar = p_avatar, hidden = hidden or hide, created_at = now() where id = old;
  else
    if (select count(*) from public.trail_reviews where user_id = me and created_at > now() - interval '1 day') >= 10 then raise exception 'That''s a lot of reviews for one day. Please try again tomorrow.'; end if;
    insert into public.trail_reviews (user_id, trail, trail_name, lat, lon, stars, body, author, avatar, hidden)
      values (me, key, trim(p_trail), p_lat, p_lon, p_stars, p_body, p_author, p_avatar, hide);
  end if;
end $$;

-- photo files. Ones from before December 28, 2026 are in a folder named after the person
create or replace function public.trail_file_own(p_name text) returns boolean language sql stable security definer set search_path = '' as $$
  select auth.uid() is not null and (split_part(p_name, '/', 1) = auth.uid()::text or exists (select 1 from public.trail_files where name = p_name and user_id = auth.uid())) $$;
create or replace function public.trail_files_mine() returns json language sql stable security definer set search_path = '' as $$
  select coalesce(json_agg(name), '[]'::json) from storage.objects where bucket_id = 'trail-photos' and public.trail_file_own(name) $$;
-- a name for a photo that's about to be sent
create or replace function public.trail_file() returns text language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); n text := 'p/' || gen_random_uuid() || '.jpg';
begin
  if me is null then raise exception 'Sign in to add a photo.'; end if;
  perform pg_advisory_xact_lock(hashtext(me::text));
  if (select count(*) from public.trail_files where user_id = me and created_at > now() - interval '1 day') >= 30 then raise exception 'You can add up to 10 photos a day.'; end if;
  insert into public.trail_files (name, user_id) values (n, me); return n;
end $$;
create or replace function public.trail_photo(p_trail text, p_lat float8, p_lon float8, p_author text, p_path text) returns void
language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); key text := lower(trim(p_trail));
begin
  if me is null then raise exception 'Sign in to add a photo.'; end if;
  if key is null or char_length(key) not between 1 and 150 or p_lat is null or p_lon is null or abs(p_lat) > 90 or abs(p_lon) > 180 then raise exception 'Photos can''t be added to that trail.'; end if;
  p_author := trim(p_author);
  if coalesce(char_length(p_author), 0) not between 1 and 30 then raise exception 'Names can be up to 30 characters.'; end if;
  if p_path is null or not exists (select 1 from public.trail_files where name = p_path and user_id = me) then raise exception 'That photo can''t be added.'; end if;
  -- the file has to be there, and 10 a day at most, so nobody can fill the list of photos to check
  if not exists (select 1 from storage.objects where bucket_id = 'trail-photos' and name = p_path) then raise exception 'That photo can''t be added.'; end if;
  if (select count(*) from public.trail_photos where user_id = me and created_at > now() - interval '1 day') >= 10 then raise exception 'You can add up to 10 photos a day.'; end if;
  insert into public.trail_photos (user_id, trail, trail_name, lat, lon, path, author) values (me, key, trim(p_trail), p_lat, p_lon, p_path, p_author);
end $$;

create or replace function public.trail_delete(p_kind text, p_id uuid) returns void language plpgsql security definer set search_path = '' as $$
begin
  if p_kind = 'review' then delete from public.trail_reviews where id = p_id and user_id = auth.uid();
  elsif p_kind = 'photo' then delete from public.trail_photos where id = p_id and user_id = auth.uid(); end if;
end $$;

-- three different people reporting something hides it until an admin looks
create or replace function public.trail_report(p_kind text, p_id uuid) returns void language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); t text;
begin
  if me is null then raise exception 'Sign in to report something.'; end if;
  if (select count(*) from public.trail_reports where reporter = me and created_at > now() - interval '1 day') >= 30 then raise exception 'That''s a lot of reports for one day. Please try again tomorrow.'; end if;
  if p_kind = 'review' then select 'review:' || user_id || ':' || trail into t from public.trail_reviews where id = p_id and user_id <> me;
  elsif p_kind = 'photo' then select 'photo:' || id into t from public.trail_photos where id = p_id and user_id <> me; end if;
  if t is null then return; end if;
  insert into public.trail_reports (reporter, target) values (me, t) on conflict do nothing;
  if public.trail_reported(t) >= 3 then
    if p_kind = 'review' then update public.trail_reviews set hidden = true where id = p_id; else update public.trail_photos set approved = false where id = p_id; end if;
  end if;
end $$;

-- everything the person posted (for "Download my data" and "Delete my data")
create or replace function public.trail_mine() returns json language sql stable security definer set search_path = '' as $$
  select json_build_object('reviews', coalesce((select json_agg(json_build_object('trail', trail_name, 'stars', stars, 'body', body, 'author', author, 'at', created_at)) from public.trail_reviews where user_id = auth.uid()), '[]'::json),
    'photos', coalesce((select json_agg(json_build_object('trail', trail_name, 'path', path, 'approved', approved, 'at', created_at)) from public.trail_photos where user_id = auth.uid()), '[]'::json)) $$;
create or replace function public.trail_delete_mine() returns void language plpgsql security definer set search_path = '' as $$
begin
  delete from public.trail_reviews where user_id = auth.uid(); delete from public.trail_photos where user_id = auth.uid();
  delete from public.trail_files f where user_id = auth.uid() and not exists (select 1 from storage.objects where bucket_id = 'trail-photos' and name = f.name);
end $$;

-- for admins: photos waiting, and anything reported. Everyone else gets null.
create or replace function public.trail_queue() returns json language sql stable security definer set search_path = '' as $$
  select case when public.trail_is_admin() then json_build_object(
    'photos', coalesce((select json_agg(x) from (select id, path, author, trail_name, approved, public.trail_reported('photo:' || id) as reports from public.trail_photos
      where not approved or public.trail_reported('photo:' || id) > 0 order by created_at limit 50) x), '[]'::json),
    'reviews', coalesce((select json_agg(x) from (select id, stars, body, author, trail_name, hidden, public.trail_reported('review:' || user_id || ':' || trail) as reports from public.trail_reviews
      where public.trail_reported('review:' || user_id || ':' || trail) between 1 and 99 order by created_at limit 50) x), '[]'::json)) end $$;
create or replace function public.trail_moderate(p_kind text, p_id uuid, p_ok boolean) returns void language plpgsql security definer set search_path = '' as $$
declare t text;
begin
  if not public.trail_is_admin() then raise exception 'Only an admin can do that.'; end if;
  if p_kind = 'photo' then
    delete from public.trail_reports where target = 'photo:' || p_id;
    if p_ok then update public.trail_photos set approved = true where id = p_id; else delete from public.trail_photos where id = p_id; end if;
  elsif p_kind = 'review' then
    select 'review:' || user_id || ':' || trail into t from public.trail_reviews where id = p_id;
    if t is null then return; end if;
    if p_ok then delete from public.trail_reports where target = t; update public.trail_reviews set hidden = false where id = p_id;
    else insert into public.trail_reports (reporter, target, weight) values (auth.uid(), t, 100) on conflict (reporter, target) do update set weight = 100;
      update public.trail_reviews set hidden = true where id = p_id; end if;
  end if;
end $$;

-- photo files: a private folder. Others can open a file only once its photo is approved.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types) values ('trail-photos', 'trail-photos', false, 1048576, array['image/jpeg'])
  on conflict (id) do update set public = false, file_size_limit = 1048576, allowed_mime_types = array['image/jpeg'];
create or replace function public.trail_file_ok(p_name text) returns boolean language sql stable security definer set search_path = '' as $$
  select public.trail_is_admin() or public.trail_file_own(p_name) or exists (select 1 from public.trail_photos where path = p_name and approved) $$;
create or replace function public.trail_can_upload(p_name text) returns boolean language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.trail_files where name = p_name and user_id = auth.uid())
    and not exists (select 1 from public.trail_photos where path = p_name) -- no swapping the file behind an approved photo
    and (select count(*) from storage.objects where bucket_id = 'trail-photos' and public.trail_file_own(name) and created_at > now() - interval '1 day') < 10 $$;
drop policy if exists "trail photos: see" on storage.objects;
create policy "trail photos: see" on storage.objects for select to anon, authenticated using (bucket_id = 'trail-photos' and public.trail_file_ok(name));
drop policy if exists "trail photos: add" on storage.objects;
create policy "trail photos: add" on storage.objects for insert to authenticated with check (bucket_id = 'trail-photos' and public.trail_can_upload(name));
drop policy if exists "trail photos: remove" on storage.objects;
create policy "trail photos: remove" on storage.objects for delete to authenticated using (bucket_id = 'trail-photos' and (public.trail_file_own(name) or public.trail_is_admin()));

revoke all on function public.trail_is_admin(), public.trail_near(float8, float8, float8, float8), public.trail_reported(text), public.trail_posts(text, float8, float8),
  public.trail_review(text, float8, float8, int, text, text, text), public.trail_photo(text, float8, float8, text, text), public.trail_delete(text, uuid), public.trail_report(text, uuid),
  public.trail_mine(), public.trail_delete_mine(), public.trail_queue(), public.trail_moderate(text, uuid, boolean), public.trail_file_ok(text), public.trail_can_upload(text),
  public.trail_file_own(text), public.trail_files_mine(), public.trail_file() from public, anon, authenticated;
grant execute on function public.trail_posts(text, float8, float8), public.trail_file_ok(text), public.trail_is_admin() to anon, authenticated;
grant execute on function public.trail_review(text, float8, float8, int, text, text, text), public.trail_photo(text, float8, float8, text, text), public.trail_delete(text, uuid), public.trail_report(text, uuid),
  public.trail_mine(), public.trail_delete_mine(), public.trail_queue(), public.trail_moderate(text, uuid, boolean), public.trail_can_upload(text),
  public.trail_file_own(text), public.trail_files_mine(), public.trail_file() to authenticated;
notify pgrst, 'reload schema';
