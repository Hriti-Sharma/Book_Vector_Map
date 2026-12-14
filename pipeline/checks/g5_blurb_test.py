"""G5: Description cut mid-word - verify blurbs are trimmed to last whole word + '...'.
Tests with 20 books.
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
        visible = ej(page, "(()=>{const cs=window.__canvasSize;const out=[];for(let i=0;i<state.books.length;i++){const p=window.__screenPos(i);if(p[0]>=0&&p[0]<cs.W&&p[1]>=0&&p[1]<cs.H&&state.visibleMask&&state.visibleMask[i]===1)out.push(i);}return out.slice(0,20);})()")
        print(f"G5: testing {len(visible)} books", flush=True)
        all_ok = True
        for bi in visible:
            pos = get_screen_pos(page, bi)
            if not pos:
                continue
            sx, sy = float(pos[0]), float(pos[1])
            r = canvas_rect(page)
            page.mouse.click(r["l"]+sx, r["t"]+sy)
            page.wait_for_timeout(400)
            blurb = ej(page, """(()=>{
              const p = document.querySelector('#sideContent p');
              return p ? p.textContent : null;
            })()""")
            # Get the raw blurb from the book data
            raw_blurb = ej(page, f"state.books[{bi}].blurb")
            if raw_blurb and len(raw_blurb) > 200:
                cut = raw_blurb.rfind(" ", 0, 200)
                if cut > 0:
                    expected = raw_blurb[:cut].rstrip() + "..."
                else:
                    expected = raw_blurb[:200] + "..."
                if blurb == expected:
                    print(f"  book {bi}: blurb trimmed correctly [{len(blurb)} chars]", flush=True)
                else:
                    all_ok = False
                    failures.append(f"book {bi}: blurb mismatch")
                    print(f"  book {bi}: MISMATCH", flush=True)
                    print(f"    expected: {expected[:80]}...", flush=True)
                    print(f"    got:      {blurb[:80]}...", flush=True)
            elif blurb:
                print(f"  book {bi}: blurb short ({len(blurb)} chars), no trim needed", flush=True)
            else:
                print(f"  book {bi}: no blurb", flush=True)
        print(f"\nG5 RESULT: {'PASS' if all_ok else 'FAIL'}", flush=True)
        browser.close()
    return 0 if all_ok else 1
if __name__ == "__main__":
    sys.exit(run())
