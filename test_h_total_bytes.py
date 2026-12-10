"""Test (h): Print transferred bytes of a full first visit (map, one click, one vibe search).
"""
import os, sys, time
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8001/web/index.html")

def run(base_url):
    print(f"TEST H: Total transferred bytes - {base_url}", flush=True)
    all_bytes = []
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width":1600,"height":900})
        page = context.new_page()
        
        def on_response(res):
            try:
                body = res.body()
                sz = len(body) if body else 0
                all_bytes.append({"url": res.url, "bytes": sz, "status": res.status})
            except Exception:
                pass
        
        page.on("response", on_response)
        ej = lambda x: page.evaluate(x)
        
        # 1. Load page
        page.goto(base_url, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true && window.__pointsVisible > 1000", timeout=30000)
        page.wait_for_timeout(1000)
        
        map_bytes = sum(b["bytes"] for b in all_bytes)
        print(f"  After map load: {len(all_bytes)} requests, {map_bytes / 1048576:.2f} MB", flush=True)
        
        # 2. Click one book
        visible = ej("""(()=>{
            const cs=window.__canvasSize; const out=[];
            for(let i=0;i<state.books.length;i++){
                const p=window.__screenPos(i);
                if(p[0]>=0&&p[0]<cs.W&&p[1]>=0&&p[1]<cs.H) out.push(i);
            }
            return out.slice(0, 10);
        })()""")
        r = ej("(()=>{const rc=document.getElementById('mapCanvas').getBoundingClientRect();return{l:rc.left,t:rc.top,w:rc.width,h:rc.height};})()")
        pos = ej(f"window.__screenPos({visible[0]})")
        pageX = int(r["l"] + pos[0]); pageY = int(r["t"] + pos[1])
        page.mouse.click(pageX, pageY)
        page.wait_for_timeout(2000)
        
        click_bytes = sum(b["bytes"] for b in all_bytes) - map_bytes
        print(f"  After click: +{click_bytes / 1024:.1f} KB", flush=True)
        
        # 3. Vibe search
        page.fill("input#vibeQ", "cozy mystery set in a small village")
        page.click("#vibeBtn")
        t0 = time.monotonic()
        while time.monotonic() - t0 < 120:
            page.wait_for_timeout(2000)
            active = ej("state.vibeActive || false")
            results = ej("state.vibeResults?.length || 0")
            if active and results > 0:
                break
        
        total_bytes = sum(b["bytes"] for b in all_bytes)
        vibe_bytes = total_bytes - map_bytes - click_bytes
        print(f"  After vibe search: +{vibe_bytes / 1048576:.2f} MB", flush=True)
        print(f"\n  TOTAL: {total_bytes / 1048576:.2f} MB", flush=True)
        print(f"    Map: {map_bytes / 1048576:.2f} MB", flush=True)
        print(f"    Click: {click_bytes / 1024:.1f} KB", flush=True)
        print(f"    Vibe: {vibe_bytes / 1048576:.2f} MB", flush=True)
        
        sorted_bytes = sorted(all_bytes, key=lambda x: x["bytes"], reverse=True)[:10]
        print(f"\n  Top 10 requests by size:", flush=True)
        for b in sorted_bytes:
            print(f"    {b['bytes']/1024:.1f} KB  {b['url']}", flush=True)
        
        browser.close()
    return True

if __name__ == "__main__":
    run(BASE_URL)