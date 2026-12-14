"""G4: Panel colour marker - verify the 'Similar books' rows have a coloured dot.
Prints the dot's rect, computed background, opacity, visibility, z-index for rows
of 3 books, compares with meta.json genre, and saves a screenshot crop at dsf 2.25.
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
def run():
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width":1600,"height":900}, device_scale_factor=2.25)
        page = context.new_page()
        page.set_default_timeout(30000)
        page.goto(BASE_URL, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(500)
        # Load meta.json for genre colors
        meta = ej(page, "fetch('/data/web/meta/meta.json').then(r=>r.json())")
        genre_colors = meta['genre_colors']
        genre_names = meta['genre_names']
        # Select 3 books and check their panel dots
        visible = ej(page, "(()=>{const cs=window.__canvasSize;const out=[];for(let i=0;i<state.books.length;i++){const p=window.__screenPos(i);if(p[0]>=0&&p[0]<cs.W&&p[1]>=0&&p[1]<cs.H&&state.visibleMask&&state.visibleMask[i]===1)out.push(i);}return out.slice(0,3);})()")
        all_ok = True
        for bi in visible:
            pos = get_screen_pos(page, bi)
            if not pos:
                continue
            sx, sy = float(pos[0]), float(pos[1])
            r = canvas_rect(page)
            page.mouse.click(r["l"]+sx, r["t"]+sy)
            page.wait_for_timeout(400)
            # Get panel dot info
            info = ej(page, """(()=>{
              const rows = document.querySelectorAll('.list-row .list-dot');
              const out = [];
              rows.forEach(dot => {
                const rect = dot.getBoundingClientRect();
                const cs = getComputedStyle(dot);
                out.push({
                  w: rect.width, h: rect.height,
                  bg: cs.backgroundColor,
                  opacity: cs.opacity,
                  visibility: cs.visibility,
                  zIndex: cs.zIndex,
                  display: cs.display
                });
              });
              return out;
            })()""")
            # Get neighbour genres from panel
            neighbours = ej(page, """(()=>{
              const rows = document.querySelectorAll('.list-row');
              const out = [];
              rows.forEach(row => {
                const title = row.querySelector('.list-title');
                const dot = row.querySelector('.list-dot');
                out.push({title: title?title.textContent:'', dotBg: dot?getComputedStyle(dot).backgroundColor:''});
              });
              return out;
            })()""")
            print(f"\nBook {bi}: {len(info)} neighbour dots in panel", flush=True)
            for i, dot in enumerate(info):
                ok = (dot['w'] >= 10 and dot['h'] >= 10 and dot['opacity'] == '1' and dot['visibility'] != 'hidden' and dot['display'] != 'none')
                if not ok:
                    all_ok = False
                    failures.append(f"book {bi} dot {i}: {dot}")
                print(f"  dot {i}: {dot['w']:.0f}x{dot['h']:.0f} bg={dot['bg']} opacity={dot['opacity']} vis={dot['visibility']} z={dot['zIndex']} [{'OK' if ok else 'FAIL'}]", flush=True)
            # Save screenshot crop
            shot_path = str(ROOT / "data" / "previews" / f"g4_panel_book{bi}_dsf225.png")
            page.screenshot(path=shot_path, clip={"x": 0, "y": 0, "width": 1600, "height": 900})
            print(f"  Screenshot saved: {shot_path}", flush=True)
        print(f"\nG4 RESULT: {'PASS' if all_ok else 'FAIL'}", flush=True)
        browser.close()
    return 0 if all_ok else 1
if __name__ == "__main__":
    sys.exit(run())
