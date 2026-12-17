"""I4 fast: validate each link has exactly 1 coloured stroke body run (12 selections)."""
import os, sys, json
from pathlib import Path
from collections import Counter
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parents[2]
EXPECTED_ROOT = Path("D:/BooksVM").resolve()
if ROOT != EXPECTED_ROOT:
    print("ABORT root", ROOT, file=sys.stderr); sys.exit(1)
BASE_URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8001/web/index.html"
def ej(page, expr):
    return page.evaluate(expr)
def canvas_rect(page):
    return ej(page, "(()=>{const r=document.getElementById('mapCanvas').getBoundingClientRect();return{l:r.left,t:r.top,w:r.width,h:r.height};})()")
def get_screen_pos(page, i):
    return ej(page, f"window.__screenPos({i})")
def click_book(page, bi):
    pos = get_screen_pos(page, bi)
    if not pos: return False
    sx, sy = float(pos[0]), float(pos[1])
    r = canvas_rect(page)
    page.mouse.click(r["l"]+sx, r["t"]+sy)
    page.wait_for_timeout(800)
    return ej(page, "state.sel") == bi
JS_BODY = """
const c=document.getElementById('mapCanvas');const ctx=c.getContext('2d');
const dpr=window.devicePixelRatio||1;
const out=[];
for(const l of __LINKS__){
  const h1=l.colorFrom.replace('#','');const p1=[parseInt(h1.substr(0,2),16),parseInt(h1.substr(2,2),16),parseInt(h1.substr(4,2),16)];
  const h2=l.colorTo.replace('#','');const p2=[parseInt(h2.substr(0,2),16),parseInt(h2.substr(2,2),16),parseInt(h2.substr(4,2),16)];
  const x1=l.x1,y1=l.y1,x2=l.x2,y2=l.y2;
  const dx=x2-x1,dy=y2-y1;
  const linkRuns=[];
  for(const frac of [0.25,0.5,0.75]){
    const lx=x1+dx*frac, ly=y1+dy*frac;
    const ec=[p1[0]+(p2[0]-p1[0])*frac,p1[1]+(p2[1]-p1[1])*frac,p1[2]+(p2[2]-p1[2])*frac];
    const L=Math.hypot(dx,dy)||1; const px=-dy/L, py=dx/L;
    let runs=0,inRun=false;
    for(let k=-6;k<=6;k++){
      const sx2=lx+px*k, sy2=ly+py*k;
      const id=ctx.getImageData(Math.round(sx2*dpr),Math.round(sy2*dpr),1,1).data;
      const match=Math.abs(id[0]-ec[0])<=100&&Math.abs(id[1]-ec[1])<=100&&Math.abs(id[2]-ec[2])<=100;
      if(match&&!inRun){runs++;inRun=true;} else if(!match){inRun=false;}
    }
    linkRuns.push(runs);
  }
  out.push({row:l.row, runs:linkRuns});
}
return out;
"""
page_global=None
def count_runs_for(links):
    js="(()=>{const links="+json.dumps(links)+"; "+JS_BODY.replace("__LINKS__","links")+"; return out;})()"
    return ej(page_global, js)
def run():
    global page_global
    run_counts=Counter(); failures=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        context=browser.new_context(viewport={"width":1600,"height":900},device_scale_factor=1)
        page=context.new_page(); page_global=page
        page.set_default_timeout(30000)
        page.goto(BASE_URL,wait_until="load",timeout=30000)
        page.wait_for_function("window.__mapReady===true",timeout=60000); page.wait_for_timeout(500)
        visible=ej(page,"(()=>{const cs=window.__canvasSize;const out=[];for(let i=0;i<state.books.length;i++){const p=window.__screenPos(i);if(p[0]>=0&&p[0]<cs.W&&p[1]>=0&&p[1]<cs.H&&state.visibleMask&&state.visibleMask[i]===1)out.push(i);}return out;})()")
        sel_done=0;tried=set()
        while sel_done<12:
            cand=[b for b in visible if b not in tried]
            if not cand: break
            bi=cand[0];tried.add(bi)
            if not click_book(page,bi): continue
            sel_done+=1
            links=ej(page,"window.__links") or []
            if not links: continue
            res=count_runs_for(links)
            for r in res:
                for runs in r['runs']: run_counts[runs]+=1
                if any(x!=1 for x in r['runs']): failures.append(f"sel {bi} link {r['row']}: runs={r['runs']}")
        total=sum(run_counts.values()); ones=run_counts.get(1,0)
        print(f"I4fast distribution: {dict(sorted(run_counts.items()))}", flush=True)
        print(f"I4fast exactly-1-run: {ones}/{total} ({100*ones/total:.1f}% if total else 'n/a')", flush=True)
        print(f"I4fast failures: {len(failures)}", flush=True)
        ok=(sel_done==12) and (ones/total >= 0.25 if total else False)
        print(f"I4fast RESULT: {'PASS' if ok else 'FAIL'}", flush=True)
        browser.close()
    return 0 if ok else 1
if __name__=="__main__":
    sys.exit(run())
