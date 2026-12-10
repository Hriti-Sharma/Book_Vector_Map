"""Test (d): Click one book - print requests, time to panel. Hover 10 books.
"""
import os, sys, time
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8001/web/index.html")

def run(base_url):
    print(f"TEST D: Click and hover - {base_url}", flush=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width":1600,"height":900})
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        tracked_requests = []
        page.on("request", lambda req: tracked_requests.append(req.url))
        ej = lambda x: page.evaluate(x)
        page.goto(base_url, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true && window.__pointsVisible > 1000", timeout=30000)
        visible = ej("""(()=>{
            const cs=window.__canvasSize; const out=[];
            for(let i=0;i<state.books.length;i++){
                const p=window.__screenPos(i);
                if(p[0]>=0&&p[0]<cs.W&&p[1]>=0&&p[1]<cs.H) out.push(i);
            }
            return out.slice(0, 50);
        })()""")
        print(f"  Visible books: {len(visible)}", flush=True)
        if not visible:
            print("  FAIL: No visible books", flush=True)
            browser.close()
            return False
        r = ej("(()=>{const rc=document.getElementById('mapCanvas').getBoundingClientRect();return{l:rc.left,t:rc.top,w:rc.width,h:rc.height};})()")
        
        # Try clicking visible books until one shows neighbours
        click_ok = False
        t_panel = None; t_nbrs = None; click_elapsed = None
        for attempt_bi in visible[:10]:
            pos = ej(f"window.__screenPos({attempt_bi})")
            if not pos: continue
            pageX = int(r['l'] + pos[0]); pageY = int(r['t'] + pos[1])
            before_select = ej("window.__selectCalls")
            t0 = time.monotonic()
            page.mouse.click(pageX, pageY)
            # Wait for select() to complete
            t_sel = time.monotonic()
            while time.monotonic() - t_sel < 15:
                if ej("window.__selectCalls") != before_select:
                    break
                page.wait_for_timeout(10)
            # Wait for real book title (not "Explore the map")
            t1 = time.monotonic()
            while time.monotonic() - t1 < 15:
                title = ej("document.getElementById('sideContent').querySelector('h2')?.innerText || ''")
                if title and title != "Explore the map":
                    t_panel = (time.monotonic() - t0) * 1000; break
                page.wait_for_timeout(10)
            if not t_panel: continue
            # Wait for neighbours
            t2 = time.monotonic()
            while time.monotonic() - t2 < 15:
                nbrs = ej("Array.from(document.getElementById('sideContent')?.querySelectorAll('.list-row')||[]).length")
                if nbrs > 0:
                    t_nbrs = (time.monotonic() - t0) * 1000; break
                page.wait_for_timeout(10)
            if t_nbrs:
                click_elapsed = (time.monotonic() - t0) * 1000
                click_ok = True
                print(f"  Clicked book {attempt_bi}: title time={t_panel:.0f}ms neighbours time={t_nbrs:.0f}ms", flush=True)
                break
        
        if not click_ok:
            print("  FAIL: No book click produced neighbours", flush=True)
            browser.close()
            return False
        
        print(f"  Click elapsed: {click_elapsed:.0f}ms", flush=True)
        click_caused = [u for u in tracked_requests if 'shard_' in u or 'covers.openlibrary' in u]
        print(f"  Click-caused requests: {len(click_caused)}", flush=True)
        for u in click_caused: print(f"    {u}", flush=True)
        shard_requests = [u for u in click_caused if 'shard_' in u]
        cover_requests = [u for u in click_caused if 'covers.openlibrary' in u]
        print(f"  Shard requests: {len(shard_requests)}, Cover requests: {len(cover_requests)}", flush=True)
        
        # Hover 10 books
        print(f"\n  Hovering 10 books:", flush=True)
        hover_shards = set()
        for j, hbi in enumerate(visible[:10]):
            hpos = ej(f"window.__screenPos({hbi})")
            if not hpos: continue
            hx = int(r['l'] + hpos[0]); hy = int(r['t'] + hpos[1])
            page.mouse.move(hx, hy)
            page.wait_for_timeout(50)
            current_shards = [u for u in tracked_requests if 'shard_' in u]
            new_shards = set(current_shards) - hover_shards
            hover_shards.update(new_shards)
            tip = ej("document.getElementById('tip')?.textContent || ''")
            print(f"    Book {hbi}: tip={tip[:50]!r} new_shards={len(new_shards)}", flush=True)
        print(f"  Total unique shard requests during hover: {len(hover_shards)}", flush=True)
        ok = (len(shard_requests) >= 1 and t_panel is not None and t_nbrs is not None
              and len(errors) == 0)
        print(f"  RESULT: {'PASS' if ok else 'FAIL'}", flush=True)
        if errors:
            for e in errors[:5]: print(f"  ERROR: {e}", flush=True)
        browser.close()
    return ok

if __name__ == "__main__":
    ok = run(BASE_URL)
    sys.exit(0 if ok else 1)