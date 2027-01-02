"""Closed roads: the cities' lists, marks on this device, other runners' reports, and a way around during a run. The lists here are made up."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import *
from test_app import RUN
from test_runs import JOG
DAY = 86400000
# a street of the first route that isn't at the start: its line, its name, and the streets that cross it
STREET = """()=>{const a=G.P[start],l=routes[0].path.map(x=>x[0]).filter(s=>s.st&&s.name&&s.len>.05&&hav(a,s.pts[s.pts.length>>1])>.25),s=l[l.length>>1];window.ST=s;
 window.CROSS=[...new Set([...G.adj[s.a],...G.adj[s.bn]].map(e=>e[1]))].filter(x=>x!==s&&x.name&&x.name!==s.name).map(x=>x.id);return [s.name,s.pts.map(p=>[p[1],p[0]])]}"""
CLEAN = "routes.length>0&&!routes.some(shutOn)"
ALONG = "ids=>ids.filter(i=>{const s=G.segById.get(i);return s&&s.shut}).length"

def city(p, rows, status=200):
    """San José's list, for the whole world, holding these: (name, line, closed, days since it began, days until it ends)"""
    now = p.evaluate("Date.now()"); f = [dict(type='Feature', geometry=dict(type='LineString', coordinates=l), properties=dict(OBJECTID=i, CLOSEDSEGMENT=n, WAZETYPE='ROAD_CLOSED' if c else 'ROAD_NOT_CLOSED',
        PROJECTDESCRIPTION='Pavement resurfacing', TRAFFICIMPACTPRIMARY='', IMPACTSTARTDATEUTC=now - a * DAY, IMPACTENDDATEUTC=now + e * DAY)) for i, (n, l, c, a, e) in enumerate(rows)]
    p.unroute('**/geo.sanjoseca.gov/**'); p.route('**/geo.sanjoseca.gov/**', lambda r: r.fulfill(status=status, body=json.dumps(dict(type='FeatureCollection', features=f)), headers={'content-type': 'application/json', 'access-control-allow-origin': '*'}))
    p.evaluate("()=>{sessionStorage.clear();CITY[0].b=[-85,-180,85,180];CITY[0].t=0;CITY[0].on=0;loadShut()}"); p.wait_for_function("CITY[0].t>0&&!CITY[0].on"); p.wait_for_timeout(500); p.wait_for_function("!active")

def reports(p, rows, status=200):
    p.unroute('**/rpc/closures_near**'); p.route('**/rpc/closures_near**', lambda r: r.fulfill(status=status, body=json.dumps(rows), headers={'content-type': 'application/json', 'access-control-allow-origin': '*'}))
    p.evaluate("async()=>{rdSeen=[];rdNo=false;await loadRoads()}"); p.wait_for_timeout(500)

def test_city_closure():
    """a road a city lists as closed: routes go around it, the page says so, streets that cross it stay open, and lane work or an old entry changes nothing"""
    with site() as u, browser() as b, page(b, u, link('suburb', 3).replace('st=0', 'st=2')) as p:
        J = p.evaluate; name, line = J(STREET); cross = J("CROSS"); was = J("routes.map(r=>r.key)"); short = name.upper().replace(' DRIVE', ' DR').replace(' AVENUE', ' AVE').replace(' ROAD', ' RD') + ' NB'
        city(p, [(short, line, True, 9, -2), (short, line, True, -3, 9)]); assert J("routes.map(r=>r.key)") == was and not J("G.cl.length"), 'one that is over, or days away, counted'
        city(p, [(short, line, False, 1, 9)]); assert J("routes.map(r=>r.key)") == was and J("workOn(routes[0]).length") == 1; assert 'not listed as closed' in J("$('clos').textContent") and 'road work on ' + name in J("$('detail').textContent"), J("$('clos').textContent")
        J("()=>{window.MID=ST.pts[ST.pts.length>>1];V.x=mx(MID[1]);V.y=my(MID[0]);V.z=17;moved=true;redraw()}"); p.wait_for_timeout(300); m = J("(()=>{const r=cv.getBoundingClientRect();return [r.left+W/2,r.top+H/2]})()"); assert not J("$('lgwk').hidden") and J("$('lgcl').hidden")
        p.mouse.move(m[0] + 30, m[1] + 30); p.mouse.move(*m); p.wait_for_timeout(300); assert 'Road work until' in J("$('tip').textContent"), J("$('tip').textContent")
        J("pick(G.segById.get(ST.id).g,MID)"); p.wait_for_timeout(200); assert 'Road work until' in J("$('pop').textContent"); J("()=>{selT=null;showing='loop';refresh()}")
        city(p, [(short, line, True, 1, 9)]); assert J(CLEAN), 'a route still uses it'; t = J("$('clos').textContent"); assert name in t and 'go around it' in t and 'City of San José' in t, t
        assert J("G.segById.get(ST.id)?.shut!=null") and not J(ALONG, cross), 'a street that only crosses it was closed too'; assert not J("$('lgcl').hidden") and 'changed to go around' in J("$('toast').textContent")
        for _ in range(3): J("$('more').click()"); p.wait_for_timeout(700); p.wait_for_function("!active&&routes.length"); assert J(CLEAN), 'Shuffle brought it back'
        J("()=>{$('clo').open=true;document.querySelector('[data-co]').click()}"); p.wait_for_timeout(500); assert not J("G.cl.length") and not J("!!$('clo')"); p.reload(); ready(p); assert J("OPN.all().length") == 1 and not p.errors, p.errors

def test_start_in_closure():
    """closed all around the start: there are still routes, with a warning, and the other closures are still avoided"""
    with site() as u, browser() as b, page(b, u, link('suburb', 3).replace('st=0', 'st=2')) as p:
        J = p.evaluate; name, line = J(STREET); near = J("G.adj[start].map(e=>[e[1].name,e[1].pts.map(p=>[p[1],p[0]])])"); city(p, [(n, l, True, 1, 9) for n, l in near] + [(name, line, True, 1, 9)])
        assert J("routes.length>0&&routes.every(shutOn)") and not J("routes.some(r=>shutOn(r).some(c=>c.k.endsWith('m%d')))" % len(near)) and J("AVOID&&!PASS.size"); far = J("i=>routes.some(r=>shutOn(r).some(c=>c.k===CITY[0].n+i))", len(near)); assert not far, 'the one further away was used as well'
        assert 'try another start' in J("$('clos').textContent") and 'goes through a closed stretch' in J("$('detail').textContent")
        J("()=>{$('shnr').click()}"); p.wait_for_timeout(300); assert 'No route of this length' in J("$('toast').textContent") and not p.errors, p.errors

def test_list_down():
    """a city's list that doesn't load: the routes stay, and the page says what it couldn't check"""
    with site() as u, browser() as b, page(b, u, link('suburb', 3)) as p:
        was = p.evaluate("routes.map(r=>r.key)"); city(p, [], 500); assert p.evaluate("routes.map(r=>r.key)") == was and 'isn’t loading' in p.evaluate("$('clos').textContent") and not p.errors
        got = p.evaluate("""()=>[CITY[1].r([{objectid:1,type:'Roadway Shared Spaces',veh_imp:'all-lanes-closed',shape:{},start_utc:'2027-01-01T10:00:00.000',end_utc:'2027-01-01T20:00:00.000'},{objectid:2,type:'Special Event',veh_imp:'all-lanes-closed',street:'FELL ST',shape:{},start_utc:'2027-01-01T10:00:00.000',end_utc:'2027-01-01T20:00:00.000'}]).map(x=>[x.id,x.f,x.e-x.a]),
          stSame('SANTA TERESA BL SB','Santa Teresa Boulevard'),stSame('EAST 14 STREET','East 14th Street'),stSame('Mclellan Avenue/Edwards Ave','Edwards Avenue'),stSame('Snell Ave','Santa Teresa Boulevard'),niceName('SANTA TERESA BL SB')]""")
        assert got == [[[2, True, 36000000]], True, True, True, False, 'Santa Teresa Blvd'], got

def test_mark():
    """someone marks a trail as blocked: routes leave it, it's still marked after a reload, and Undo brings it back"""
    with site() as u, browser() as b, page(b, u, link('park', 3), phone=True) as p:
        J = p.evaluate; reports(p, [], 404)
        J("()=>{const s=routes[0].path.map(x=>x[0]).filter(s=>s.name&&!s.st).sort((a,b)=>b.len-a.len)[0];window.B=s.pts[s.pts.length>>1];pick(s.g,B)}"); p.wait_for_timeout(300); J("$('dbl').click()"); p.wait_for_timeout(200)
        assert J("$('bkd').open") and not p.locator('#bkl').is_visible(), 'offers to warn others with no place to send it'; p.tap('#bko'); p.wait_for_timeout(100); assert J("$('bkd').open") and 'Choose' in J("$('bkm').textContent"), 'sent without saying what it is'
        p.tap('#bkr label:has-text("Fallen tree")'); assert not p.locator('#bki').is_visible(); p.tap('#bko'); p.wait_for_timeout(900); assert J(CLEAN) and J("BLK.all().length") == 1 and not J("RQ.all().length")
        assert J("nearestOn(B,G.segs.filter(s=>s.shut)).d") < .003; J("document.querySelector('.route').click()"); p.wait_for_timeout(300); p.reload(); ready(p); p.wait_for_timeout(500); assert J(CLEAN) and 'fallen tree or debris' in J("$('clos').textContent")
        J("()=>{$('clo').open=true;document.querySelector('[data-co]').click()}"); p.wait_for_timeout(500); assert not J("BLK.all().length+G.cl.length") and not p.errors, p.errors

def test_reports():
    """one runner's report is a warning, two close the road, and someone signed out has theirs kept until they sign in"""
    with site() as u, browser() as b, page(b, u, link('suburb', 3).replace('st=0', 'st=2')) as p:
        J = p.evaluate; name, line = J(STREET); row = lambda bad, ok: [dict(line=[[y, x] for x, y in line][:8], at='2027-01-01', bad=bad, ok=ok)]; was = J("routes.map(r=>r.key)")
        reports(p, row(1, 0)); assert J("routes.map(r=>r.key)") == was and '1 runner reported' in J("$('detail').textContent"); reports(p, row(2, 2)); assert not J("G.cl.length"), 'as many say it is open'
        reports(p, row(2, 0)); assert J(CLEAN) and '2 runners reported' in J("$('clos').textContent"); reports(p, [dict(line='<img src=x>', at='<b>', bad=9, ok=0), dict(line=[['<b>', 1], [2, 3]], at='2027-01-01', bad=9, ok=0), None]); assert not J("G.cl.length") and not p.errors, p.errors
        J("()=>{lastClick=ST.pts[1];pick(G.segById.get(ST.id)?G.segById.get(ST.id).g:G.groups.find(g=>g.name===ST.name),ST.pts[1]);$('dbl').click();$('bke').checked=true;$('bkr').querySelector('input[value=\"1\"]').click();$('bko').click()}"); p.wait_for_timeout(900)
        q = J("RQ.all()"); assert len(q) == 1 and q[0]['k'] == 'x' and q[0]['w'] is True and q[0]['y'] == 1 and len(q[0]['ps']) == 8 and J("$('signin').open"), q

def test_spot():
    """tapping a street on the map: "Blocked here?" marks that exact spot, with a reason from the list or their own words, and nobody else's words are run as code"""
    with site() as u, browser() as b, page(b, u, link('suburb', 3).replace('st=0', 'st=2'), phone=True) as p:
        J = p.evaluate; reports(p, []); name, line = J(STREET); J("()=>{window.AT=ST.pts[ST.pts.length>>1];const c=18;V.x=mx(AT[1]);V.y=my(AT[0]);V.z=c;moved=true;redraw();document.querySelector('#mw').scrollIntoView({block:'start'})}"); p.wait_for_timeout(400)
        m = J("(()=>{const r=cv.getBoundingClientRect();return [r.left+W/2,r.top+H/2]})()"); p.touchscreen.tap(*m); p.wait_for_timeout(600); assert J("showing") in ('pin', 'trail') and p.locator('#pbl').is_visible(), J("[showing,$('pop').textContent]")
        p.tap('#pbl'); p.wait_for_timeout(200); assert name in J("$('bkt').textContent"); J("()=>{$('bke').checked=true}"); p.tap('#bkr label:has-text("Other")'); p.tap('#bko'); assert 'Type' in J("$('bkm').textContent") and J("document.activeElement.id") == 'bki'
        p.fill('#bki', '  sink  hole <img src=x onerror="window.BAD=1"> '); p.keyboard.press('Enter'); p.wait_for_timeout(900); x = J("BLK.all()"); assert len(x) == 1 and x[0]['y'] == 7 and x[0]['z'].startswith('sink hole <img'), x
        assert J("hav(BLK.all()[0].p,AT)*5280") < 15 and J("G.cl.length>0&&G.cl.every(g=>hav(g.p,AT)*5280<15)") and J(CLEAN), 'not where they tapped'; assert '“sink hole <img' in J("$('clos').textContent") and not J("window.BAD||document.querySelectorAll('#clos img').length")
        q = J("RQ.all()"); assert q[0]['y'] == 7 and q[0]['z'] == x[0]['z'] and J("$('signin').open"); J("()=>{$('signin').close();OPN.put([])}")
        reports(p, [dict(line=[[y, x] for x, y in line][:8], at='2027-01-01', bad=2, ok=0, why=7, note='<img src=x onerror="window.BAD=1">'), dict(line=[[1, 1], [1, 1.001]], at='2027-01-01', bad=2, ok=0, why='<b>', note=5)]); J("()=>{BLK.put([]);SHV++;reshut(1)}"); p.wait_for_timeout(400)
        assert '“<img src=x' in J("$('clos').textContent") and not J("window.BAD||document.querySelectorAll('#clos img').length") and not p.errors, (J("$('clos').textContent"), p.errors)

def test_opened_route():
    """a route someone opens from a link isn't swapped for another: it's shown with a warning, and one press finds others"""
    with site() as u, browser() as b, page(b, u, link('suburb', 3).replace('st=0', 'st=2')) as p:
        J = p.evaluate; name, line = J(STREET); h = J("routeHash(routes[0])"); p.goto('about:blank'); p.goto(u + '#' + h); ready(p); k = J("routes[sel].key"); city(p, [(name, line, True, 1, 9)])
        assert J("routes[sel].key") == k and J("!!shutOn(routes[sel])") and name in J("$('shn').textContent"), J("$('detail').textContent")[:200]; J("$('shnr').click()"); p.wait_for_timeout(500); assert J(CLEAN) and not p.errors, p.errors

def around(jobs):
    with site() as u, browser() as b:
        for place, st, i, f in jobs:
            with page(b, u, link(place, 3).replace('st=0', f'st={st}'), phone=True, init=RUN) as p:
                J = p.evaluate; J(JOG); J("([i,f])=>{const R=anew(i);window.FULL=R;jog(R,0,R.dist*f)}", [i, f]); p.tap('#rblk'); p.wait_for_timeout(250); assert not p.locator('#bkl').is_visible(), 'nobody can sign in during a run'
                p.tap('#bko'); p.wait_for_timeout(700); say = (place, st, i, f); assert J("RUN.dt") == 1, (say, J("$('toast').textContent")); J("()=>{window.R2=RUN.r}")
                assert J("hav(R2.pts[0],RUN.pos)*5280") < 60 and J("hav(R2.pts[R2.pts.length-1],G.P[start])*5280") < 5 and J("Math.max(...R2.pts.slice(1).map((q,i)=>hav(q,R2.pts[i])))*5280") < 130, (say, 'the way has a hole in it')
                assert not J("R2.path.slice(1).some(([s])=>s.shut)"), (say, 'it goes through the blocked part again'); assert J("SAY.some(s=>/^Head (north|south|east|west)/.test(s[1]))"), J("SAY.slice(-3)")
                J("()=>{jog(R2,0,R2.dist);stand(30,R2.pts[R2.pts.length-1])}"); assert J("RUN.done") and not J("said('wrong way')"), (say, J("SAY.slice(-4)")); J("runEnd(false)"); p.wait_for_timeout(200); assert J("!RUN&&routes[sel]===FULL") and not p.errors, (say, p.errors)

def test_blocked_on_a_trail():
    """the way ahead is blocked during a run on trails: a way around it leads on along the route and back to the start"""
    around([('park', 1, 1, .5), ('hills', 0, 0, .35)])
def test_blocked_on_a_street():
    """the same on streets, and on an out and back"""
    around([('suburb', 2, 0, .3), ('park', 1, 2, .3)])

def test_no_way_around():
    """blocked with no other way: it says so, offers the way back to the start, and the run goes on"""
    with site() as u, browser() as b, page(b, u, link('hills', 3), phone=True, init=RUN) as p:
        J = p.evaluate; J(JOG); J("()=>{const R=anew(0);jog(R,0,.5);const o=astar;window.astar0=o;astar=()=>null;$('rblk').click();$('bko').click()}"); p.wait_for_timeout(600)
        assert 'no way around' in J("$('toast').textContent") and not J("RUN.dt") and J("!!RUN&&!!RUN.t") and not p.errors, (J("$('toast').textContent"), p.errors)

if __name__ == '__main__': main(globals())
