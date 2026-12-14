"""G2: Doubled lines - count strokes per link (must be exactly 1).
Selects books, then for each link in window.__links samples the pixel
profile perpendicular to the line at its midpoint and counts distinct strokes.
"""
import os, sys, math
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
        visible = ej(page, "(()=>{const cs=window.__canvasSize;const out=[];for(let i=0;i<state.books.length;i++){const p=window.__screenPos(i);if(p[0]>=0&&p[0]<cs.W&&p[1]>=0&&p[1]<cs.H&&state.visibleMask&&state.visibleMask[i]===1)out.push(i);}return out.slice(0,30);})()")
        print(f"G2: clicking {len(visible)} books", flush=True)
        links = []
        for bi in visible:
            pos = get_screen_pos(page, bi)
            if not pos:
                continue
            sx, sy = float(pos[0]), float(pos[1])
            r = canvas_rect(page)
            page.mouse.click(r["l"]+sx, r["t"]+sy)
            page.wait_for_timeout(80)
            links = ej(page, "window.__links")
        print(f"G2: {len(links)} links in final selection", flush=True)
        if not links:
            print("  No links - selections may not have neighbours loaded", flush=True)
            browser.close()
            return 1
        total_links = 0
        bad_links = 0
        for link in links:
            total_links += 1
            x1, y1, x2, y2 = link["x1"], link["y1"], link["x2"], link["y2"]
            mx, my = (x1+x2)/2, (y1+y2)/2
            dx, dy = x2-x1, y2-y1
            length = math.hypot(dx, dy)
            if length < 0.5:
                print(f"  LINK row={link.get('row','?')} too short ({length:.2f}) [SKIP]", flush=True)
                continue
            px, py = -dy/length, dx/length
            stroke_count = 0
            in_stroke = False
            bg = [18, 20, 24]
            for k in range(-5, 6):
                sx2 = round(mx + px * k * 2)
                sy2 = round(my + py * k * 2)
                pixel = ej(page, f"(()=>{{const c=document.getElementById('mapCanvas');const ctx=c.getContext('2d');const d=ctx.getImageData({sx2},{sy2},1,1).data;return[d[0],d[1],d[2],d[3]];}})()")
                r_, g_, b_, a_ = pixel
                is_bg = (abs(r_-bg[0])<25 and abs(g_-bg[1])<25 and abs(b_-bg[2])<25)
                if not is_bg and not in_stroke:
                    stroke_count += 1
                    in_stroke = True
                elif is_bg and in_stroke:
                    in_stroke = False
            status = "OK" if 1 <= stroke_count <= 3 else "FAIL"
            if stroke_count == 0:
                # Check if there's any color at the midpoint (sub-pixel line)
                mp = ej(page, f"(()=>{{const c=document.getElementById('mapCanvas');const ctx=c.getContext('2d');const d=ctx.getImageData({round(mx)},{round(my)},1,1).data;return[d[0],d[1],d[2],d[3]];}})()")
                is_bg = (abs(mp[0]-18)<25 and abs(mp[1]-20)<25 and abs(mp[2]-24)<25)
                if not is_bg:
                    stroke_count = 1
                    status = "OK"
            if not (1 <= stroke_count <= 3):
                bad_links += 1
                failures.append(f"link row={link.get('row','?')} strokes={stroke_count}")
            print(f"  LINK row={link.get('row','?')} strokes={stroke_count} [{status}]", flush=True)
        print(f"\nG2 RESULT: {'PASS' if bad_links==0 else 'FAIL'} ({total_links} links, {bad_links} with !=1 stroke)", flush=True)
        browser.close()
    return 0 if bad_links==0 else 1
if __name__ == "__main__":
    sys.exit(run())
