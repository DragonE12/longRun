"""Pretend runs: turns, shortcuts, breaks, a locked phone, a second lap and the way back, checked against where the runner really is."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import browser, link, main, page, site
from test_app import RUN

# jog(R,a,b): from mile a to b of route R, one position every 2 seconds with a few feet of error; stand(s,p): s seconds in one place. SAY: [where they really are, what was said]
JOG = """()=>{S.mute=true;window.SAY=[];window.POS=0;window.K=0;const o=speak;speak=(t,w)=>{SAY.push([POS,t]);return o(t,w)};const near=(q,e)=>[q[0]+Math.sin(K*.7)*e,q[1]+Math.cos(K*.45)*e];
window.jog=(R,a,b,pace=540)=>{const s=b>a?1:-1;for(let d=a;s*(b-d)>0;d+=s*2/pace){K++;POS=d;go(near(spotAt(R,d),2e-5),2)}};window.line=(p,q)=>{const n=Math.ceil(hav(p,q)/(2/540));for(let i=1;i<=n;i++){K++;go(near([p[0]+(q[0]-p[0])*i/n,p[1]+(q[1]-p[1])*i/n],2e-5),2)}};
window.stand=(s,p)=>{for(let i=0;i<s;i+=5){K++;go(near(p,2e-5),5)}};window.said=w=>SAY.filter(s=>s[1].includes(w)).length;
window.anew=i=>{if(RUN)runEnd(false);document.querySelectorAll('dialog[open]').forEach(d=>d.close());SAY=[];runStart(routes[i]);return routes[i]}}"""
def run(b, u, place, miles, st=0):
    return page(b, u, link(place, miles).replace('st=0', f'st={st}'), phone=True, init=RUN)

def test_two_turns():
    """on a path, two turns are not said as one that points the other way; across a street they still are; and a turn after the turnaround comes after it"""
    with site() as u, browser() as b, page(b, u, link()) as p:
        two = """st=>{const P=[[0,0],[-.0008,-.0005],[-.00055,-.0005],[-.0012,-.0001],[-.003,.0004]].map(q=>[47+q[0],-122+q[1]]),r={kind:'loop',laps:1,pts:P,legs:[{name:'A',at:0}]};ensureXY(r);r.dist=r.pd[4];r.pd=[...r.pd];
          const ev=[{at:r.pd[1],k:'g',n:'',st,d:'x',b:true,h:'Turn back'},{at:r.pd[2],k:'g',n:'B',st:0,d:'x',h:'Turn left onto <b>B</b>'}];oneTurn(r,ev);return ev.map(e=>e.h.replace(/<[^>]+>/g,''))}"""
        assert p.evaluate(two, 0) == ['Turn back', 'Turn left onto B'], p.evaluate(two, 0)
        assert len(p.evaluate(two, 1)) == 1, 'a link between two sides of a street became two turns'
        got = p.evaluate("""()=>{const P=[[0,0],[.0145,0],[0,0]].map(q=>[47+q[0],-122+q[1]]),r={kind:'ob',laps:1,pts:P,path:[],stops:[]};ensureXY(r);r.dist=r.pd[2];const h=r.dist/2;r.legs=[{name:'A',at:0,len:h+.008},{name:'B',at:h+.008,len:h}];return cueList(r,true).map(e=>e.k).join('')}""")
        assert got == 'suge', f'the turn after the turnaround came first: {got}'

def test_break_near_turnaround():
    """a paused break shortly before the turnaround is not taken for the way back"""
    with site() as u, browser() as b, run(b, u, 'hills', 3) as p:
        J = p.evaluate; J(JOG); assert J("routes[2].kind") == 'ob'
        for at in (1.26, 1.32, 1.38):
            J("a=>{const R=anew(2);jog(R,0,a,600);$('rpause').click();stand(300,spotAt(R,a));$('rpause').click();jog(R,a,1.46,600)}", at)
            assert not J("said('Heading back')+said('heading away')") and abs(J("RUN.at") - 1.46) < .03, (at, J("[RUN.at,SAY.slice(-3)]"))

def test_locked_over_turnaround():
    """the phone was locked while they turned around: the place on the route and the distance are right again at once"""
    with site() as u, browser() as b:
        for place, st, i in (('suburb', 0, 0), ('park', 1, 2)):
            with run(b, u, place, 3, st) as p:
                J = p.evaluate; J(JOG); assert J("i=>routes[i].kind", i) == 'ob'
                J("i=>{const R=anew(i);jog(R,0,1.25);SKEW+=216000;jog(R,1.65,1.68)}", i)
                assert abs(J("RUN.at") - 1.68) < .03 and abs(J("RUN.gd") - 1.68) < .06, (place, J("[RUN.at,RUN.gd]"))

def test_locked_and_stood_still():
    """after a phone was locked near the turnaround, it waits to see which way they set off: standing still isn't taken for the way back, nor the other way round"""
    with site() as u, browser() as b, run(b, u, 'hills', 3) as p:
        J = p.evaluate; J(JOG); assert J("routes[2].kind") == 'ob'; half = J("routes[2].dist/2")
        for away, on in ((.14, 1), (.2, 1), (.14, -1), (.2, -1)):  # on: still on the way out, or on the way back
            J("([a,on])=>{const R=anew(2),h=R.dist/2;jog(R,0,h-a-.1);SKEW+=300000;const s=on>0?h-a:h+a;SAY=[];jog(R,s,s+.004);window.first=$('rcue').textContent;jog(R,s+.004,s+.05);window.want=s+.05}", [away, on])
            assert abs(J("RUN.at-want")) < .02, (away, on, J("[RUN.at,want,SAY]")); assert not J("said('Heading back')+said('heading away')"), J("SAY"); assert 'Finding your place' in J("first"), J("first")
            assert abs(J("RUN.gd") - J("want")) < .06, (away, on, J("[RUN.gd,want]"))

def test_other_path_beside():
    """following another path or street close beside the route is noticed, but not the far side of the same street"""
    with site() as u, browser() as b, run(b, u, 'city', 3, 1) as p:
        J = p.evaluate; J(JOG); got = J("""()=>{const o=[];for(let ri=0;ri<routes.length&&o.length<4;ri++){const R=routes[ri];ensureXY(R);for(const g of G.segs){if(g.len<.13||o.length>3)continue;const K=[];for(let d=.02;d<g.len-.01;d+=.01){let i=1;while(g.cum[i]<d&&i<g.pts.length-1)i++;const f=(d-g.cum[i-1])/((g.cum[i]-g.cum[i-1])||1),q=[0,1].map(j=>g.pts[i-1][j]+(g.pts[i][j]-g.pts[i-1][j])*f),a=along(R,q,0,0,1e9);K.push({q,d:a.d*1609,s:a.s})}
            const L=K[0].s<K[K.length-1].s?K:K.reverse(),a=L[0].s,z=L[L.length-1].s,leg=R.legs.filter(l=>l.at<=a).pop();if(K.some(k=>k.d<17||k.d>43)||K.reduce((n,k)=>n+k.d,0)/K.length<26||z-a<.07||a<.3||z>R.dist-.25||leg&&leg.name&&leg.name===g.name)continue;
            anew(ri);jog(R,a-.25,a);if(RUN.off)continue;SAY=[];for(let i=1;i<L.length;i++)line(L[i-1].q,L[i].q);const heard=said('off the route');jog(R,z,z+.08,540);o.push([heard,said('Back on the route'),RUN.off])}}return o}""")
        assert len(got) > 1 and all(x == [1, 1, 0] for x in got), got
        J("()=>{const R=anew(0);for(let d=0;d<1.5;d+=2/540){K++;const q=spotAt(R,d),h=(bear(spotAt(R,Math.max(0,d-.01)),spotAt(R,d+.01))+90)*rd;go([q[0]+Math.cos(h)*14/111320,q[1]+Math.sin(h)*14/111320/Math.cos(q[0]*rd)],2)}}"); assert not J("said('off the route')"), J("SAY")

def test_second_lap():
    """running on after the finish: no "off the route" while on it, not "the wrong way" where the route starts and ends on the same path, and quiet on the way home"""
    with site() as u, browser() as b, run(b, u, 'park', 6, 1) as p:
        J = p.evaluate; J(JOG)
        for i in range(J("routes.length")):
            J("i=>{const R=anew(i);jog(R,0,R.dist);stand(30,spotAt(R,R.dist));SAY=[];window.myR=R}", i); assert J("!!RUN.done"), 'the finish went unnoticed'
            J("jog(myR,0,.6)"); assert not J("said('off the route')+said('wrong way')"), (i, J("SAY")); assert abs(J("RUN.at") - .6) < .03, (i, J("RUN.at"))
        J("()=>{const R=anew(0);jog(R,0,R.dist);stand(30,spotAt(R,R.dist));SAY=[];const p=spotAt(R,0);line(p,[p[0]+.008,p[1]+.012])}"); assert not J("said('the route')"), J("SAY")

def test_shortcut():
    """after a shortcut the place on the route is found again, also where the route comes by more than once"""
    with site() as u, browser() as b, run(b, u, 'park', 6, 1) as p:
        J = p.evaluate; J(JOG); J("()=>{const R=anew(1);window.myR=R;jog(R,0,4.55);line(spotAt(R,4.55),spotAt(R,5.74));SAY=[];jog(R,5.74,6.1)}")
        assert abs(J("RUN.at") - 6.1) < .03 and J("RUN.off") == 0, J("[RUN.at,RUN.off]"); assert not J("said('off the route')"), J("SAY")

def test_folded_path():
    """where the path folds back beside itself, a little GPS error doesn't move them on to the other side"""
    with site() as u, browser() as b, run(b, u, 'hills', 3) as p:
        J = p.evaluate; J(JOG); assert J("routes[2].kind") == 'ob'
        worst = J("""()=>{const R=anew(2);let w=0;for(let d=0;d<1.49;d+=1/1200){K++;POS=d;const p=spotAt(R,d);go([p[0]+6e-5*Math.sin(K/60),p[1]+8.4e-5*Math.cos(K/78)],1);if(d>.1)w=Math.max(w,Math.abs(RUN.at-d))}return w}""")
        assert worst < .06 and not J("said('Heading back')"), f'{worst:.2f} mi off'; return f'at most {worst * 5280:.0f} ft off'

def test_rough_gps():
    """a phone that says it can be 100 ft out isn't taken at its word for a few seconds, but really leaving the route is still noticed"""
    with site() as u, browser() as b, run(b, u, 'suburb', 3, 2) as p:
        J = p.evaluate; J(JOG); J("()=>{const R=anew(0);jog(R,0,.5);window.side=(m,n,acc)=>{const p=spotAt(R,.5),h=(bear(spotAt(R,.49),spotAt(R,.51))+90)*rd;for(let i=0;i<n;i++)go([p[0]+Math.cos(h)*m/111320,p[1]+Math.sin(h)*m/111320/Math.cos(p[0]*rd)],2,acc)};side(49,5,30)}")
        assert not J("said('off the route')"), J("SAY.slice(-2)"); J("side(75,4,30)"); assert J("said('off the route')") == 1

def test_short_way_back():
    """the way back to the start doesn't depend on which of two paths side by side the GPS happens to pick"""
    with site() as u, browser() as b, run(b, u, 'park', 6, 1) as p:
        J = p.evaluate; J(JOG); D = J("()=>{const R=anew(2);jog(R,0,.95);const o=[];for(let k=0;k<12;k++){const p=spotAt(R,.95);RUN.pos=[p[0]+7e-5*Math.sin(k*.52),p[1]+1e-4*Math.cos(k*.52)];o.push(homeWay().dist)}return o}")
        assert max(D) - min(D) < .1, f'{min(D):.2f} or {max(D):.2f} mi'

if __name__ == '__main__': main(globals())
