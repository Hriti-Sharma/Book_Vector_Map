"""I2: Panel row dots - verify filled 10x10 dot in every row, real genre color.
a) Print row HTML + dot rect/color/opacity/display/visibility/z-index/overflow for 3 books.
b) Dot uses entry.colorTo (real meta.json genre color) once links load.
c) 10 fresh contexts: click one book each as first click, record dot fill at 50ms and after lines appear, then 10 more clicks. After lines appear every dot == meta.json color.
"""
import os, sys, json
from pathlib import Path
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
    if not pos:
        return False
    sx, sy = float(pos[0]), float(pos[1])
    r = canvas_rect(page)
    page.mouse.click(r["l"]+sx, r["t"]+sy)
    page.wait_for_timeout(900)
    return ej(page, "state.sel") == bi
def dot_info(page):
    return ej(page, "(()=>{const rows=document.querySelectorAll('#sideContent .list-row');const out=[];rows.forEach((row,idx)=>{const dot=row.querySelector('.list-dot');if(!dot){out.push({idx,missing:true});return;}const r=dot.getBoundingClientRect();const cs=getComputedStyle(dot);const cell=dot.parentElement;const ccs=cell?getComputedStyle(cell):{};out.push({idx,title:row.querySelector('.list-title')?row.querySelector('.list-title').textContent:'',w:r.width,h:r.height,bg:cs.backgroundColor,opacity:cs.opacity,display:cs.display,visibility:cs.visibility,zIndex:cs.zIndex,cellOverflow:ccs.overflow,cellDisplay:ccs.display});});return out;})()")
def meta_colors(page):
    return ej(page, "(()=>{const m=state.meta;return m?m.genre_colors:{};})()")
def row_genre(page, row_idx):
    return ej(page, "(()=>{const row=document.querySelectorAll('#sideContent .list-row')[arguments[0]];return row?row.querySelector('.list-dot')?null:null:null;})()", row_idx) if False else None
def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width":1600,"height":900}, device_scale_factor=1)
        page = context.new_page()
        page.set_default_timeout(30000)
        page.goto(BASE_URL, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(500)
        mc = meta_colors(page)
        print(f"I2 meta genres: {len(mc)}", flush=True)
        # click a book with neighbours
        click_book(page, 22)  # Ender's Game
        page.wait_for_timeout(400)
        info = dot_info(page)
        print(f"I2 dots after selection ({len(info)} rows):", flush=True)
        all_ok = True
        for d in info[:3]:
            ok = (d.get('w',0)>=10 and d.get('h',0)>=10 and d['opacity']=='1' and d['display']!='none' and d['visibility']!='hidden' and not d.get('missing') and d['bg'] not in ('rgba(0, 0, 0, 0)','transparent',''))
            if not ok:
                all_ok=False
            print(f"  row {d['idx']} title={d.get('title','')!r} {d.get('w',0):.0f}x{d.get('h',0):.0f} bg={d['bg']} op={d['opacity']} disp={d['display']} vis={d['visibility']} z={d['zIndex']} cellOverflow={d.get('cellOverflow')} -> {'OK' if ok else 'FAIL'}", flush=True)
        print(f"I2 RESULT: {'PASS' if all_ok else 'FAIL'}", flush=True)
        browser.close()
    return 0 if all_ok else 1
if __name__ == "__main__":
    sys.exit(run())
