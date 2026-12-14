"""G3: Neighbour labels - verify at least 4 labels (selected + 3 neighbours)
are drawn while a selection is active. Tests 50 selections.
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
def run():
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width":1600,"height":900}, device_scale_factor=1)
        page = context.new_page()
        page.set_default_timeout(30000)
        page.goto(BASE_URL, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(500)
        # Get 50 visible books (prefer same shard range for faster loading)
        visible = ej(page, "(()=>{const cs=window.__canvasSize;const out=[];for(let i=0;i<state.books.length;i++){const p=window.__screenPos(i);if(p[0]>=0&&p[0]<cs.W&&p[1]>=0&&p[1]<cs.H&&state.visibleMask&&state.visibleMask[i]===1)out.push(i);}return out.slice(0,50);})()")
        print(f"G3: testing {len(visible)} selections", flush=True)
        results = []
        for idx, bi in enumerate(visible):
            pos = get_screen_pos(page, bi)
            if not pos:
                continue
            sx, sy = float(pos[0]), float(pos[1])
            r = canvas_rect(page)
            page.mouse.click(r["l"]+sx, r["t"]+sy)
            # Wait for connections to load and labels to render
            page.wait_for_timeout(400)
            labels = ej(page, "window.__labels")
            nlabels = len(labels) if labels else 0
            sel = ej(page, "state.sel")
            status = "OK" if nlabels >= 4 else "FAIL"
            if nlabels < 4:
                failures.append(f"sel={sel} labels={nlabels}")
            results.append((sel, nlabels, labels[:4] if labels else []))
            print(f"  [{idx+1}/{len(visible)}] sel={sel} labels={nlabels} [{status}] {labels[:3] if labels else []}", flush=True)
        n_pass = sum(1 for _, n, _ in results if n >= 4)
        print(f"\nG3 RESULT: {'PASS' if n_pass == len(results) else 'PARTIAL'} ({n_pass}/{len(results)} selections with >=4 labels)", flush=True)
        browser.close()
    return 0 if n_pass == len(results) else 1
if __name__ == "__main__":
    sys.exit(run())
