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
def pixel_at_from_img(img, sx, sy, img_w, img_h):
    """Sample pixel from screenshot image."""
    x = max(0, min(img_w-1, int(round(sx))))
    y = max(0, min(img_h-1, int(round(sy))))
    return img.getpixel((x, y))

def marker_present_at_img(img, cx, cy, img_w, img_h):
    """Check if marker ring pixels are present near center (cx, cy) in screenshot image."""
    bg = (20, 22, 26)
    for dx in range(-14, 15, 2):
        for dy in range(-14, 15, 2):
            if dx == 0 and dy == 0:
                continue
            col = pixel_at_from_img(img, cx + dx, cy + dy, img_w, img_h)
            if any(abs(col[i] - bg[i]) > 40 for i in range(3)):
                return True
    return False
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
            page.wait_for_timeout(800)
            # Wait for render to complete with markers
            page.wait_for_function("() => { const sm = window.__searchMarkers || []; return sm.length > 0; }", timeout=5000)
            page.wait_for_timeout(200)
            # Get canvas offset for screenshot pixel mapping
            cv = ej(page, "(()=>{const r=document.getElementById('mapCanvas').getBoundingClientRect();return{l:r.left,t:r.top};})()")
            # Take one screenshot for pixel verification
            import io
            from PIL import Image
            shot = page.screenshot(path=None, type="png")
            img = Image.open(io.BytesIO(shot)).convert("RGB")
            img_w, img_h = img.size
            info = ej(page, "(()=>{const sm=window.__searchMarkers||[];const cnt=document.getElementById('searchCount');return{n:sm.length, cnt:cnt?cnt.textContent:'', first:sm[0]?{row:sm[0].row,x:sm[0].x,y:sm[0].y}:null};})()")
            # pixel test on first marker - check ring pixels, not center (transparent)
            marker_present = False
            if info['first']:
                cx = info['first']['x'] + cv['l']
                cy = info['first']['y'] + cv['t']
                marker_present = marker_present_at_img(img, cx, cy, img_w, img_h)
            if info['n'] > 0 and marker_present:
                n_ok += 1
                print(f"  J2 [{qi+1}/20] q={q!r} markers={info['n']} cnt={info['cnt']!r} marker_pixel=present", flush=True)
            else:
                # Debug: print some pixel values around the first marker
                debug_pixels = ""
                if info['first']:
                    cx = info['first']['x'] + cv['l']
                    cy = info['first']['y'] + cv['t']
                    for dx, dy in [(0,0), (10,0), (0,10), (-10,0), (0,-10), (7,7), (-7,-7)]:
                        col = pixel_at_from_img(img, cx+dx, cy+dy, img_w, img_h)
                        debug_pixels += f"({dx},{dy})={col} "
                failures.append(f"q={q!r} n={info['n']} marker_present={marker_present} cnt={info['cnt']!r} pixels={debug_pixels}")
                print(f"  J2 [{qi+1}/20] q={q!r} markers={info['n']} marker_pixel={marker_present} -> FAIL pixels={debug_pixels}", flush=True)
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
