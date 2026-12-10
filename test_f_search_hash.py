"""Test (f): Search prefix files on demand + hash deep link.
"""
import os, sys, time, json
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8001/web/index.html")

def run(base_url):
    print(f"TEST F: Search prefix + hash deep link - {base_url}", flush=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width":1600,"height":900})
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        search_requests = []
        index_requests = []
        page.on("request", lambda req: search_requests.append(req.url) if "/search/" in req.url else None)
        page.on("request", lambda req: index_requests.append(req.url) if "index.json" in req.url else None)
        ej = lambda x: page.evaluate(x)
        page.goto(base_url, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true && window.__pointsVisible > 1000", timeout=30000)
        
        # Test 1: Type "Hunger" in search box - should load search/hu.json
        print("\n  Search 'Hunger':", flush=True)
        page.fill("input#q", "Hunger")
        page.wait_for_timeout(1500)
        hu_requests = [u for u in search_requests if "hu" in u.lower()]
        print(f"    Search requests: {hu_requests}", flush=True)
        
        # Check side panel shows results
        panel_text = ej("document.getElementById('sideContent')?.innerText || ''")
        print(f"    Panel text starts: {panel_text[:100]!r}", flush=True)
        
        # Test 2: Type "Atomic" - should load search/at.json
        print("\n  Search 'Atomic':", flush=True)
        page.fill("input#q", "Atomic")
        page.wait_for_timeout(1500)
        at_requests = [u for u in search_requests if "at" in u.lower()]
        print(f"    Search requests: {at_requests}", flush=True)
        
        # Test 3: Hash deep link - first load a book's shard to get its work_key
        print("\n  Hash deep link:", flush=True)
        # Click a book first to load its shard and get work_key
        visible = ej("""(()=>{
            const cs=window.__canvasSize; const out=[];
            for(let i=0;i<state.books.length;i++){
                const p=window.__screenPos(i);
                if(p[0]>=0&&p[0]<cs.W&&p[1]>=0&&p[1]<cs.H) out.push(i);
            }
            return out.slice(0, 20);
        })()""")
        r = ej("(()=>{const rc=document.getElementById('mapCanvas').getBoundingClientRect();return{l:rc.left,t:rc.top,w:rc.width,h:rc.height};})()")
        
        wk = None
        for attempt_bi in visible[:5]:
            pos = ej(f"window.__screenPos({attempt_bi})")
            if not pos: continue
            pageX = int(r['l'] + pos[0]); pageY = int(r['t'] + pos[1])
            page.mouse.click(pageX, pageY)
            page.wait_for_timeout(1500)
            wk = ej(f"state.books[{attempt_bi}]?.work_key || null")
            title = ej("document.getElementById('sideContent')?.querySelector('h2')?.innerText || ''")
            if wk and title != "Explore the map":
                print(f"    Book {attempt_bi}: work_key={wk!r}, title={title!r}", flush=True)
                break
        
        if wk:
            page.goto(f"{base_url}#wk={wk}&z=5&tx=100&ty=200", wait_until="load", timeout=30000)
            page.wait_for_function("window.__mapReady === true && window.__pointsVisible > 1000", timeout=30000)
            page.wait_for_timeout(3000)
            title = ej("document.getElementById('sideContent')?.querySelector('h2')?.innerText || ''")
            print(f"    Panel title after hash: {title!r}", flush=True)
            idx_reqs = [u for u in index_requests if "index.json" in u]
            print(f"    index.json requests: {len(idx_reqs)}", flush=True)
        else:
            print("    SKIP: Could not get work_key", flush=True)
        
        ok = len(errors) == 0
        print(f"\n  RESULT: {'PASS' if ok else 'FAIL'}", flush=True)
        if errors:
            for e in errors[:5]: print(f"  ERROR: {e}", flush=True)
        browser.close()
    return ok

if __name__ == "__main__":
    ok = run(BASE_URL)
    sys.exit(0 if ok else 1)