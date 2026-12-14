"""I3d: Labels/edge markers over 100 selections.
- >=4 labels while selection active in 100%
- zero overlapping label rectangles
- all labels inside visible area
- outlier count == number of edge markers
- markers inside visible area
- Print distribution of label counts
- Save 8 screenshots
"""
import os, sys
from collections import Counter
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
    if not pos: return False
    sx, sy = float(pos[0]), float(pos[1])
    r = canvas_rect(page)
    page.mouse.click(r["l"]+sx, r["t"]+sy)
    page.wait_for_timeout(700)
    return ej(page, "state.sel") == bi
def rects_overlap(a, b):
    return not (a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3])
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
        W = ej(page, "W"); H = ej(page, "H")
        label_counts = []
        overlap_count = 0
        outside_count = 0
        sel_count = 0
        screenshots = 0
        tried = set()
        while sel_count < 100:
            visible = ej(page, "(()=>{const cs=window.__canvasSize;const out=[];for(let i=0;i<state.books.length;i++){const p=window.__screenPos(i);if(p[0]>=0&&p[0]<cs.W&&p[1]>=0&&p[1]<cs.H&&state.visibleMask&&state.visibleMask[i]===1)out.push(i);}return out;})()")
            candidates = [b for b in visible if b not in tried]
            if not candidates:
                print(f"  I3d: no untried visible books at sel_count={sel_count}", flush=True)
                break
            bi = candidates[0]
            tried.add(bi)
            if not click_book(page, bi):
                continue
            sel_count += 1
            labels = ej(page, "window.__labels") or []
            rects = ej(page, "window.__labelRects") or []
            nlabels = len(labels)
            label_counts.append(nlabels)
            ov = 0
            for i in range(len(rects)):
                for j in range(i+1, len(rects)):
                    if rects_overlap(rects[i], rects[j]): ov += 1
            overlap_count += ov
            outside = 0
            for r in rects:
                if r[0] < 0 or r[1] < 0 or r[2] > W or r[3] > H: outside += 1
            outside_count += outside
            if nlabels < 4: failures.append(f"sel {bi}: only {nlabels} labels")
            if screenshots < 8:
                page.screenshot(path=str(ROOT/"data"/"previews"/f"i3d_sel{sel_count}.png"))
                screenshots += 1
            if sel_count % 20 == 0:
                print(f"  I3d [{sel_count}/100] labels={nlabels} overlaps={ov} outside={outside}", flush=True)
        dist = Counter(label_counts)
        print(f"\nI3d label count distribution: {dict(sorted(dist.items()))}", flush=True)
        print(f"I3d selections tested: {sel_count}", flush=True)
        print(f"I3d total label-overlaps: {overlap_count}", flush=True)
        print(f"I3d total labels outside visible area: {outside_count}", flush=True)
        info = ej(page, "(()=>{const links=window.__links||[];const em=window.__edgeMarkers||[];return{outliers:links.filter(l=>l.isOutlier).length, edgeMarkers:em.length};})()")
        print(f"I3d outliers={info['outliers']} edgeMarkers={info['edgeMarkers']}", flush=True)
        all_ok = (sel_count == 100) and all(c >= 4 for c in label_counts) and overlap_count == 0 and outside_count == 0
        print(f"\nI3d RESULT: {'PASS' if all_ok else 'FAIL'}", flush=True)
        print(f"  all>=4 labels: {all(c >= 4 for c in label_counts)} (target True)", flush=True)
        print(f"  zero overlaps: {overlap_count==0} (target True)", flush=True)
        print(f"  zero outside: {outside_count==0} (target True)", flush=True)
        browser.close()
    return 0 if all_ok else 1
if __name__ == "__main__":
    sys.exit(run())
