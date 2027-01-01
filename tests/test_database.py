"""The SQL files on a throwaway database, with two people and an admin. Nothing here touches the real one.

Needs pgserver (a small Postgres that lives in a folder). Supabase's own parts (sign-in, photo storage, email) are stood in for."""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import ROOT, main
try: import pgserver
except ImportError: print('skipped: pip install pgserver'); sys.exit(0)
A, B, C, ADMIN = ('%08d-0000-4000-8000-000000000000' % i for i in (1, 2, 3, 9)); KEY = 'test-key'
STUB = """create role anon nologin; create role authenticated nologin; create schema auth; create schema storage; grant usage on schema auth, storage to anon, authenticated;
create table auth.users (id uuid primary key, email text, created_at timestamptz default now());
create function auth.uid() returns uuid language sql stable as $$ select nullif(current_setting('request.uid', true), '')::uuid $$; grant execute on function auth.uid() to anon, authenticated;
create table storage.buckets (id text primary key, name text, public boolean, file_size_limit bigint, allowed_mime_types text[]);
create table storage.objects (id uuid primary key default gen_random_uuid(), bucket_id text, name text, owner uuid, created_at timestamptz default now()); alter table storage.objects enable row level security; grant all on storage.objects to anon, authenticated;
create schema net; create table net._http_response (id bigint, status_code int); create sequence net.s; create function net.http_post(url text, headers jsonb, body jsonb) returns bigint language sql as $$ select nextval('net.s') $$;
create schema cron; create function cron.schedule(a text, b text, c text) returns bigint language sql as $$ select 1::bigint $$; create schema vault; create table vault.decrypted_secrets (name text, decrypted_secret text); insert into vault.decrypted_secrets values ('resend_key', 'x'), ('alert_email', 'x@example.com');
alter default privileges in schema public grant all on tables to anon, authenticated; alter default privileges in schema public grant execute on functions to anon, authenticated;"""
read = lambda f: open(os.path.join(ROOT, f), encoding='utf-8').read()

class DB:
    def __enter__(self):
        self.dir = tempfile.mkdtemp(prefix='lr'); self.s = pgserver.get_server(self.dir, cleanup_mode='delete'); self.bin = os.path.join(os.path.dirname(pgserver.__file__), 'pginstall/bin/psql')
        self.sql(STUB); self.sql(re.search(r'```sql\n(create table routes.*?)```', read('README.md'), re.S)[1])
        for _ in range(2):  # all of them say they are safe to run again
            for f in ('reviews', 'stops-and-account', 'closures', 'counts', 'alerts'):
                t = re.sub(r'create extension [^;]+;', '', read(f'supabase/{f}.sql')); self.sql(re.sub(r"<> '[0-9a-f]{64}'", f"<> '{hashlib.sha256(KEY.encode()).hexdigest()}'", t))
        self.sql(''.join(f"insert into auth.users values ('{u}', 'u@example.com');" for u in (A, B, C, ADMIN)) + f"insert into trail_admins values ('{ADMIN}')"); return self
    def __exit__(self, *a): self.s.cleanup(); shutil.rmtree(self.dir, ignore_errors=True)
    def sql(self, q, who=None, may=True):
        """who: None the owner, '' a visitor, or someone's id. may=False: it has to be refused, and what it says comes back"""
        role = '' if who is None else f"set request.uid = '{who}'; set role {'authenticated' if who else 'anon'};\n"
        r = subprocess.run([self.bin, self.s.get_uri(), '-qAt', '-v', 'ON_ERROR_STOP=1'], input=role + q, capture_output=True, text=True)
        assert (r.returncode == 0) == may, (q[:120], who, r.stderr[:300] or 'it was allowed'); return r.stdout.strip() if may else r.stderr
REVIEW = lambda body='Nice': f"select trail_review('Green Trail', 47.6, -122.3, 5, '{body}', 'Name', 'https://evil.example/x.jpg')"
POSTS = "select trail_posts('green trail', 47.6, -122.3)"

def test_private():
    """people can't read or change each other's saved routes, or open any table directly"""
    with DB() as d:
        d.sql("insert into routes (h, data) values ('one', '{\"n\":1}')", A); assert d.sql("select count(*) from routes", A) == '1' and d.sql("select count(*) from routes", B) == '0'; d.sql("select count(*) from routes", '', may=False)  # a refusal, not an empty list
        d.sql(f"insert into routes (user_id, h, data) values ('{A}', 'two', '{{}}')", B, may=False); d.sql("update routes set data = '{}'; delete from routes", B); assert d.sql("select data->>'n' from routes", A) == '1'
        for t in ('trail_reviews', 'trail_photos', 'trail_reports', 'trail_admins', 'stop_reports', 'road_reports', 'site_counts', 'trail_alerts'):
            for who in ('', A): d.sql(f'select * from {t}', who, may=False); d.sql(f'delete from {t}', who, may=False)
        d.sql(f"insert into trail_admins values ('{A}')", A, may=False)
        for f in ('trail_mine()', 'stops_mine()', 'account_delete()', "trail_send('a','b')", 'trail_alert()', "stop_report('w','[[1,1]]',false)", 'closures_mine()', 'closures_delete_mine()', "closure_report('[[1,1],[1,1.001]]',true)"): d.sql('select ' + f, '', may=False)
        for f in ("trail_send('a','b')", 'trail_alert()', "trail_reported('x')"): d.sql('select ' + f, A, may=False)

def test_reviews():
    """reviews: one each, no foreign pictures, hidden after three reports, and only an admin can bring them back"""
    with DB() as d:
        d.sql(REVIEW(), '', may=False); d.sql(REVIEW(), A); d.sql(REVIEW('Changed'), A); p = json.loads(d.sql(POSTS, '')); assert p['count'] == 1 and p['reviews'][0]['body'] == 'Changed' and p['reviews'][0]['avatar'] is None and 'user_id' not in p['reviews'][0]
        i = p['reviews'][0]['id']; d.sql(f"select trail_delete('review', '{i}')", B); assert json.loads(d.sql(POSTS, ''))['count'] == 1, 'someone else deleted it'
        for _ in range(3): d.sql(f"select trail_report('review', '{i}')", B)
        assert json.loads(d.sql(POSTS, ''))['count'] == 1, 'one person hid it alone'; d.sql(f"select trail_report('review', '{i}')", C); d.sql(f"select trail_report('review', '{i}')", ADMIN); assert json.loads(d.sql(POSTS, ''))['count'] == 0
        d.sql(f"select trail_delete('review', '{i}')", A); d.sql(REVIEW('Again'), A); assert json.loads(d.sql(POSTS, ''))['count'] == 0, 'posting again got around the reports'
        assert d.sql('select trail_queue()', A) == '' and len(json.loads(d.sql('select trail_queue()', ADMIN))['reviews']) == 1; i = d.sql("select id from trail_reviews"); d.sql(f"select trail_moderate('review', '{i}', true)", A, may=False); d.sql(f"select trail_moderate('review', '{i}', true)", ADMIN); assert json.loads(d.sql(POSTS, ''))['count'] == 1
        assert 'lot of reviews' in d.sql(''.join(f"select trail_review('T{n}', 1, 1, 5, 'x', 'N', null);" for n in range(11)), B, may=False)

def test_photos():
    """photos: seen by others only once approved, and nobody can add to or remove from someone else's folder"""
    with DB() as d:
        f, g = d.sql('select trail_file()', A), d.sql('select trail_file()', A); assert A not in f; d.sql('select trail_file()', '', may=False); put = lambda n: f"insert into storage.objects (bucket_id, name) values ('trail-photos', '{n}')"; see = "select count(*) from storage.objects"
        d.sql(put(f), B, may=False); d.sql(put(f), '', may=False); d.sql(put(f"{A}/{C}.jpg"), A, may=False); d.sql(put(f), A); d.sql(f"select trail_photo('Green Trail', 47.6, -122.3, 'N', '{f}')", B, may=False); d.sql(f"select trail_photo('Green Trail', 47.6, -122.3, 'N', '{f}')", A)
        assert [d.sql(see, w) for w in ('', B, A, ADMIN)] == ['0', '0', '1', '1'] and json.loads(d.sql(POSTS, B))['photos'] == []
        d.sql(f"select trail_photo('Green Trail', 47.6, -122.3, 'N', '{g}')", A, may=False)  # that file was never sent
        assert json.loads(d.sql('select trail_files_mine()', A)) == [f] and json.loads(d.sql('select trail_files_mine()', B)) == []
        d.sql("delete from storage.objects", B); assert d.sql(see) == '1'; i = d.sql('select id from trail_photos'); d.sql(f"select trail_moderate('photo', '{i}', true)", ADMIN); assert d.sql(see, '') == '1' and len(json.loads(d.sql(POSTS, ''))['photos']) == 1

def test_stops():
    """broken-stop reports: one vote each, never who, and they can be taken back"""
    with DB() as d:
        say = lambda w='false': f"select stop_report('w', '[[47.68, -122.33]]', {w}, 0)"; near = lambda: json.loads(d.sql("select stops_near(47, -123, 48, -122)", ''))
        for _ in range(3): d.sql(say(), A)
        assert near()[0]['bad'] == 1 and set(near()[0]) == {'k', 'lat', 'lon', 'bad', 'ok', 'bad_at', 'ok_at', 'why'}; d.sql(say(), B); assert near()[0]['bad'] == 2; d.sql(say('true'), B); assert (near()[0]['bad'], near()[0]['ok']) == (1, 1); d.sql(say('null'), A); d.sql(say('null'), B); assert near() == []
        assert json.loads(d.sql("select stops_near(-90, -180, 90, 180)", '')) == []; d.sql("select stop_report('x', '[[1,1]]', false)", A, may=False); d.sql("select stop_report('w', '[[999,1]]', false)", A, may=False)

def test_blocked_roads():
    """blocked-road reports: one vote each per place, never who, only short clean lines, typed words only once checked, and they can be taken back"""
    with DB() as d:
        say = lambda c='true', l='[[47.68, -122.33], [47.6805, -122.33], [47.681, -122.33]]': f"select closure_report('{l}', {c})"; near = lambda: json.loads(d.sql("select closures_near(47, -123, 48, -122)", ''))
        for _ in range(3): d.sql(say(), A)
        n = near(); assert len(n) == 1 and set(n[0]) == {'line', 'at', 'bad', 'ok', 'why', 'note'} and n[0]['bad'] == 1 and n[0]['line'] == [[47.68, -122.33], [47.6805, -122.33], [47.681, -122.33]], n
        d.sql(say(l='[[47.6801, -122.33], [47.681, -122.33001]]'), B); assert [x['bad'] for x in near()] == [2, 2]; d.sql(say('false'), B); n = near(); assert len(n) == 1 and (n[0]['bad'], n[0]['ok']) == (1, 1)
        d.sql(say('null'), A); assert near() == []; d.sql(say('null'), B); assert d.sql('select count(*) from road_reports') == '0'
        for bad in ('[[47.68, -122.33]]', '[[47, -122], [48, -122]]', '[[999, 1], [999, 1]]', '[["<b>", 1], [1, 1]]', '[[1, 1, 1], [1, 1, 1]]', '{}', 'null', json.dumps([[1, 1]] * 9), '[[1, null], [1, 1]]', '[1, 2]'): d.sql(say(l=bad), A, may=False)
        d.sql("select closure_report('[[10, 10], [10.001, 10]]', true, 7, E'  a big\n hole <b> ' || repeat('x', 200))", A); far = lambda: json.loads(d.sql("select closures_near(9, 9, 11, 11)", ''))[0]
        assert far()['note'] is None and not far()['why'], 'words nobody has checked are public'; assert d.sql('select closures_queue()', B) == ''; d.sql('select closures_moderate(1, true)', B, may=False); i = d.sql('select id from road_reports')
        d.sql(f"insert into trail_admins values ('{C}')"); w = json.loads(d.sql('select closures_queue()', C)); assert len(w) == 1 and w[0]['note'].startswith('a big hole <b> xxx') and len(w[0]['note']) == 80 and set(w[0]) == {'id', 'note', 'lat', 'lon'}
        d.sql(f'select closures_moderate({i}, true)', C); assert far()['why'] == 7 and far()['note'].startswith('a big hole') and json.loads(d.sql('select closures_queue()', C)) == []; d.sql(f'select closures_moderate({i}, false)', C); assert far()['note'] is None and far()['bad'] == 1
        d.sql("select closure_report('[[10, 10], [10.001, 10]]', true, 2, 'not kept')", A); assert far()['why'] == 2 and d.sql('select count(note) from road_reports') == '0'; d.sql("select closure_report('[[10, 10], [10.001, 10]]', true, 8)", A, may=False); d.sql('delete from road_reports')
        d.sql(say(), A); assert len(json.loads(d.sql('select closures_mine()', A))) == 1 and json.loads(d.sql('select closures_mine()', B)) == []; assert json.loads(d.sql("select closures_near(-90, -180, 90, 180)", '')) == []
        d.sql("update road_reports set created_at = now() - interval '15 days'"); assert near() == []; d.sql('select closures_delete_mine()', B); assert d.sql('select count(*) from road_reports') == '1'; d.sql('select closures_delete_mine()', A); assert d.sql('select count(*) from road_reports') == '0'
        assert 'lot of reports' in d.sql(''.join(f"select closure_report('[[{n}, 1], [{n}.001, 1]]', true);" for n in range(21)), C, may=False)

def test_leaving():
    """Delete my account removes everything of that person and nothing of anyone else"""
    with DB() as d:
        for w in (A, B): d.sql("insert into routes (h, data) values ('one', '{}');" + REVIEW() + ";select stop_report('w', '[[47.68, -122.33]]', false, 0);select closure_report('[[47.68, -122.33], [47.681, -122.33]]', true)", w)
        d.sql('select account_delete()', '', may=False); f = d.sql('select trail_file()', A); d.sql(f"insert into storage.objects (bucket_id, name) values ('trail-photos', '{A}/{B}.jpg')"); d.sql(f"insert into storage.objects (bucket_id, name) values ('trail-photos', '{f}')", A); assert 'photos' in d.sql('select account_delete()', A, may=False); d.sql('delete from storage.objects', A); d.sql('select account_delete()', A)
        for t in ('routes', 'trail_reviews', 'stop_reports', 'road_reports'): assert d.sql(f"select count(*) from {t} where user_id = '{A}'") == '0' and d.sql(f"select count(*) from {t} where user_id = '{B}'") == '1', t
        assert d.sql('select count(*) from auth.users') == '3'

def test_counts():
    """the totals: only known names and sensible numbers, a ceiling, and no reading without the key"""
    with DB() as d:
        add = lambda j: d.sql(f"select count_add('{j}')", ''); [add(j) for j in ('{"visit":1,"gpx":2}', '{"visit":1}', '{"evil":5}', '{"visit":-3}', '{"visit":1.5}', '{"visit":"9"}', '[1]', 'null', '{"visit":{"a":1}}')]
        assert d.sql("select string_agg(what || n, ',' order by what) from site_counts") == 'gpx2,visit2'; add('{"visit":9999}'); assert d.sql("select n from site_counts where what = 'visit'") == '52'
        d.sql("update site_counts set n = 19990 where what = 'visit'"); add('{"visit":50}'); assert d.sql("select n from site_counts where what = 'visit'") == '20000'
        t = "now() - interval '1 day', now() + interval '1 hour'"; assert 'key' in d.sql(f"select count_read('no', {t})", '', may=False); r = json.loads(d.sql(f"select count_read('{KEY}', {t})", '')); assert {x['what']: x['n'] for x in r['rows']} == {'visit': 20000, 'gpx': 2, 'account': 4}
        d.sql(f"select count_read('{KEY}', now() - interval '9 years', now())", '', may=False)

if __name__ == '__main__': main(globals())
