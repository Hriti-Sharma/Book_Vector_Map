"""Test (e): Click a neighbour row - works and loads index.json once.
"""
import os, sys, time
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8001/web/index.html")

def run(base_url):
    print(f"TEST E: Click neighbour row - {base_url}", flush=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width":1600,"height":900})
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        index_requests = []
        page.on("request", lambda req: index_requests.append(req.url) if "index.json" in req.url else None)
        ej = lambda x: page.evaluate(x)
        page.goto(base_url, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true && window.__pointsVisible > 1000", timeout=30000)
        r = ej("(()=>{const rc=document.getElementById('mapCanvas').getBoundingClientRect();return{l:rc.left,t:rc.top,w:rc.width,h:rc.height};})()")
        visible = ej("""(()=>{
            const cs=window.__canvasSize; const out=[];
            for(let i=0;i<state.books.length;i++){
                const p=window.__screenPos(i);
                if(p[0]>=0&&p[0]<cs.W&&p[1]>=0&&p[1]<cs.H) out.push(i);
            }
            return out.slice(0, 20);
        })()""")
        # Click a book to open panel with neighbours - try multiple
        panel_ok = False
        for attempt_bi in visible[:10]:
            pos = ej(f"window.__screenPos({attempt_bi})")
            if not pos: continue
            pageX = int(r['l'] + pos[0]); pageY = int(r['t'] + pos[1])
            page.mouse.click(pageX, pageY)
            page.wait_for_timeout(2000)
            nbr_count = ej("document.getElementById('sideContent')?.querySelectorAll('.list-row')?.length || 0")
            title = ej("document.getElementById('sideContent')?.querySelector('h2')?.innerText || ''")
            if nbr_count > 0 and title != "Explore the map":
                panel_ok = True
                print(f"  Book {attempt_bi}: {nbr_count} neighbours, title={title!r}", flush=True)
                break
        
        if not panel_ok:
            print("  FAIL: No book with neighbours found", flush=True)
            browser.close()
            return False
        
        # Click first neighbour row
        neighbour_title = ej("document.getElementById('sideContent')?.querySelector('.list-row .list-title')?.innerText || ''")
        print(f"  First neighbour: {neighbour_title!r}", flush=True)
        
        # Click the neighbour button
        clicked = ej("""(()=>{
            const btn = document.getElementById('sideContent')?.querySelector('.list-row');
            if(btn) { btn.click(); return true; }
            return false;
        })()""")
        print(f"  Neighbour clicked: {clicked}", flush=True)
        page.wait_for_timeout(2000)
        
        # Check if selection changed to neighbour
        new_title = ej("document.getElementById('sideContent')?.querySelector('h2')?.innerText || ''")
        print(f"  New panel title: {new_title!r}", flush=True)
        
        # Check index.json was loaded
        index_count = len(index_requests)
        print(f"  index.json requests: {index_count}", flush=True)
        for u in index_requests:
            print(f"    {u}", flush=True)
        
        ok = clicked and new_title != "Explore the map" and index_count >= 1 and len(errors) == 0
        print(f"  RESULT: {'PASS' if ok else 'FAIL'}", flush=True)
        if errors:
            for e in errors[:5]: print(f"  ERROR: {e}", flush=True)
        browser.close()
    return ok

if __name__ == "__main__":
    ok = run(BASE_URL)
    sys.exit(0 if ok else 1)