"""J2: Search results marked on map - ring markers + count text.
- up to 50 results: ring radius 10 CSS px (white 2px outline + genre colour) above dim overlay
- count text "N results" near search box; >50: "showing 50 of N"
- click row selects book; hover row highlights marker
- pixel test: marker pixels present at expected position for 20 queries
"""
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
def canvas_rect(page):
    return ej(page, "(()=>{const r=document.getElementById('mapCanvas').getBoundingClientRect();return{l:r.left,t:r.top,w:r.width,h:r.height};})()")
def get_screen_pos(page, i):
    return ej(page, f"window.__screenPos({i})")
def type_query(page, q):
    el = page.locator("input#q")
    el.click()
    el.fill("")
    for ch in q:
        el.type(ch, delay=15)
        page.wait_for_timeout(20)
    page.wait_for_timeout(400)
def pixel_at(page, sx, sy):
    r = canvas_rect(page)
    return ej(page, f"(()=>{{const c=document.getElementById('mapCanvas');const ctx=c.getContext('2d');const d=ctx.getImageData(Math.round({sx}*window.devicePixelRatio),Math.round({sy}*window.devicePixelRatio),1,1).data;return[d[0],d[1],d[2]];}})()")
def run():
    queries = ["The Rivalry","Dune","Foundation","Neuromancer","Harry Potter","1984","Catch-22","Ender",
               "The Hobbit","The Martian","Sapiens","Becoming","Educated","Circe","The Song of Achilles",
               "Normal People","The Vanishing Half","Pachinko","The Nightingale","The Seven Husbands"]
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width":1600,"height":900}, device_scale_factor=1)
        page = context.new_page()
        page.set_default_timeout(30000)
        page.goto(BASE_URL, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(500)
        n_ok = 0
        for qi, q in enumerate(queries):
            type_query(page, q)
            page.wait_for_timeout(500)
            info = ej(page, "(()=>{const sm=window.__searchMarkers||[];const cnt=document.getElementById('searchCount');return{n:sm.length, cnt:cnt?cnt.textContent:'', first:sm[0]?{row:sm[0].row,x:sm[0].x,y:sm[0].y}:null};})()")
            # pixel test on first marker
            marker_present = False
            if info['first']:
                col = pixel_at(page, info['first']['x'], info['first']['y'])
                bg = (20,22,26)
                marker_present = any(abs(col[i]-bg[i])>40 for i in range(3))
            if info['n'] > 0 and marker_present:
                n_ok += 1
                print(f"  J2 [{qi+1}/20] q={q!r} markers={info['n']} cnt={info['cnt']!r} marker_pixel=present", flush=True)
            else:
                failures.append(f"q={q!r} n={info['n']} marker_present={marker_present} cnt={info['cnt']!r}")
                print(f"  J2 [{qi+1}/20] q={q!r} markers={info['n']} marker_pixel={marker_present} -> FAIL", flush=True)
        print(f"\nJ2 pixel test: {n_ok}/{len(queries)} queries had marker present", flush=True)
        # click first result of "The Rivalry"
        type_query(page, "The Rivalry")
        page.wait_for_timeout(500)
        nres = ej(page, "document.querySelectorAll('#searchWrap .list-row').length")
        if nres > 0:
            page.locator("#searchWrap .list-row").first.click()
            page.wait_for_timeout(800)
            print(f"J2 click first Rivalry result: sel={ej(page,'state.sel')}", flush=True)
        browser.close()
    all_ok = (n_ok == len(queries)) and (len(failures)==0)
    print(f"\nJ2 RESULT: {'PASS' if all_ok else 'FAIL'} ({n_ok}/{len(queries)} markers present)", flush=True)
    return 0 if all_ok else 1
if __name__ == "__main__":
    sys.exit(run())
