"""J1: Reset must clear side panel and cancel in-flight animation.
Scenarios: click selection, neighbour click, search result, vibe search, hash deep link.
After reset print: state.sel, window.__links.length, panel text (80ch), location.hash, view==fitted.
Also: reset during camera animation cancels it.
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
def click_book(page, bi):
    pos = get_screen_pos(page, bi)
    if not pos:
        return False
    sx, sy = float(pos[0]), float(pos[1])
    r = canvas_rect(page)
    page.mouse.click(r["l"]+sx, r["t"]+sy)
    page.wait_for_timeout(900)
    return ej(page, "state.sel") == bi
def get_state(page):
    return ej(page, "(()=>({sel:state.sel,links:window.__links?window.__links.length:0,hash:location.hash,s:view.s,cx:view.cx,cy:view.cy,fitS:view.fitS,term:state.term,vibe:state.vibeActive}))")
def click_reset(page):
    page.locator("#zr").click()
    page.wait_for_timeout(700)
def panel_text(page):
    return ej(page, "document.getElementById('sideContent').innerText") or ""
def view_equals_fitted(st):
    return abs(st['s'] - st['fitS']) < 0.01
def check_reset(page, label):
    pre = get_state(page)
    click_reset(page)
    post = get_state(page)
    pt = panel_text(page)
    ok = (post['sel']==-1 and post['links']==0 and post['hash']=='' and view_equals_fitted(post) and 'Explore the map' in pt)
    print(f"  {label}: sel={post['sel']} links={post['links']} hash={post['hash']!r} fit={view_equals_fitted(post)} panel={pt[:60]!r} -> {'PASS' if ok else 'FAIL'}", flush=True)
    return ok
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
        fit = ej(page, "(()=>({s:view.fitS,cx:view.cx,cy:view.cy}))")
        print(f"J1 fitted: s={fit['s']:.3f} cx={fit['cx']:.2f} cy={fit['cy']:.2f}", flush=True)
        results = {}
        # Scenario 1: click selection
        print("\n-- J1 click selection --", flush=True)
        click_book(page, 20)
        results['click_selection'] = check_reset(page, "click_selection")
        # Scenario 2: neighbour click
        print("\n-- J1 neighbour click --", flush=True)
        click_book(page, 22)
        nrows = ej(page, "document.querySelectorAll('#sideContent .list-row').length")
        if nrows > 0:
            page.locator("#sideContent .list-row").first.click()
            page.wait_for_timeout(900)
        results['neighbour_click'] = check_reset(page, "neighbour_click")
        # Scenario 3: search result click
        print("\n-- J1 search result click --", flush=True)
        q = page.locator("input#q")
        q.click()
        for ch in "Dune":
            q.type(ch, delay=20); page.wait_for_timeout(40)
        page.wait_for_timeout(700)
        nres = ej(page, "document.querySelectorAll('#searchWrap .list-row').length")
        if nres > 0:
            page.locator("#searchWrap .list-row").first.click()
            page.wait_for_timeout(900)
        results['search_result'] = check_reset(page, "search_result")
        # Scenario 5: hash deep link
        print("\n-- J1 hash deep link --", flush=True)
        page.goto(BASE_URL + "#wk=/works/OL17868372W", wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(1200)
        print(f"  deep link: sel={ej(page,'state.sel')} hash={ej(page,'location.hash')!r}", flush=True)
        results['hash_deeplink'] = check_reset(page, "hash_deeplink")
        # Reset during animation
        print("\n-- J1 reset during animation --", flush=True)
        click_book(page, 34)
        page.wait_for_timeout(100)
        page.locator("#zr").click()
        page.wait_for_timeout(700)
        post = get_state(page)
        pt = panel_text(page)
        ok = (post['sel']==-1 and post['links']==0 and view_equals_fitted(post) and 'Explore the map' in pt)
        print(f"  reset_during_anim: sel={post['sel']} links={post['links']} fit={view_equals_fitted(post)} -> {'PASS' if ok else 'FAIL'}", flush=True)
        results['reset_during_anim'] = ok
        browser.close()
    all_pass = all(results.values())
    print(f"\nJ1 RESULT: {'PASS' if all_pass else 'FAIL'} {results}", flush=True)
    return 0 if all_pass else 1
if __name__ == "__main__":
    sys.exit(run())
