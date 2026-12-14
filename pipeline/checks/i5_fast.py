"""I5 fast: grid vs brute force within radius 8/16 (3000 positions, 5 views)."""
import os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parents[2]
EXPECTED_ROOT = Path("D:/BooksVM").resolve()
if ROOT != EXPECTED_ROOT:
    print("ABORT root", ROOT, file=sys.stderr); sys.exit(1)
BASE_URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8001/web/index.html"
def ej(page, expr):
    return page.evaluate(expr)
JS = """
(()=>{
const cs=window.__canvasSize||{W:1600,H:900};const W=cs.W,H=cs.H;
const books=state.books;const vm=state.visibleMask||[];
function project(b){const s=view.s;return[W/2+(b.x-view.cx)*s,H/2-(b.y-view.cy)*s];}
function brute(x,y,R){let bi=-1,bd=1e9;for(let i=0;i<books.length;i++){if(!vm||vm[i]!==1)continue;const b=books[i];const [px,py]=project(b);const d=Math.hypot(px-x,py-y);if(d<bd&&d<=R){bd=d;bi=i;}}return bi;}
const out={};
for(const R of [8,16]){let mism=0,total=0;for(let t=0;t<3000;t++){const mx=Math.random()*W,my=Math.random()*H;const gh=hitGrid(mx,my);let gv=-1;if(gh>=0){const b=books[gh];const [px,py]=project(b);const d=Math.hypot(px-mx,py-my);if(d<=R)gv=gh;}const bf=brute(mx,my,R);total++;if(gv!==bf)mism++;}out[R]={mism,total};}return out;
})()
"""
def run():
    grand={8:{'mism':0,'total':0},16:{'mism':0,'total':0}}
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        context=browser.new_context(viewport={"width":1600,"height":900},device_scale_factor=1)
        page=context.new_page();page.set_default_timeout(30000)
        page.goto(BASE_URL,wait_until="load",timeout=30000)
        page.wait_for_function("window.__mapReady===true",timeout=60000);page.wait_for_timeout(500)
        views=[("first",None),("zoom2","view.s=2;view.cx=0;view.cy=0;gridDirty=true;scheduleRender();"),("zoom4","view.s=4;view.cx=0;view.cy=0;gridDirty=true;scheduleRender();"),("zoom05","view.s=0.5;view.cx=0;view.cy=0;gridDirty=true;scheduleRender();"),("offset","view.cx=5;view.cy=-3;gridDirty=true;scheduleRender();")]
        for vname,vset in views:
            if vset: ej(page,vset);page.wait_for_timeout(300)
            res=ej(page,JS)
            for R in (8,16):grand[R]['mism']+=res[str(R)]['mism'];grand[R]['total']+=res[str(R)]['total']
            print(f"I5a {vname}: R8={res['8']['mism']} R16={res['16']['mism']}",flush=True)
        print(f"\nI5a GRAND: R8 mismatches={grand[8]['mism']}/{grand[8]['total']} R16 mismatches={grand[16]['mism']}/{grand[16]['total']}",flush=True)
        ok=grand[8]['mism']==0 and grand[16]['mism']==0
        print(f"I5a RESULT: {'PASS' if ok else 'FAIL'}",flush=True)
        browser.close()
    return 0 if ok else 1
if __name__=="__main__":
    sys.exit(run())
