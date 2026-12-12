"""C4: Reset test - verify reset clears everything."""
from __future__ import annotations
import os, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8001/web/index.html")

def run(base_url):
    results = {}
    for scheme in ("light", "dark"):
        ok = run_reset_test(base_url, scheme, 1600, 900, 1)
        results[f"reset_{scheme}_desktop"] = ok
    return results

def run_reset_test(base_url, scheme, vp_w, vp_h, dpr):
    print(f"\n{'='*70}")
    print(f"C4 RESET TEST: scheme={scheme} viewport={vp_w}x{vp_h}", flush=True)
    print(f"{'='*70}", flush=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width":vp_w,"height":vp_h}, device_scale_factor=dpr, color_scheme=scheme)
        page = context.new_page()
        page.goto(base_url, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true && window.__pointsVisible > 1000", timeout=30000)
        ej = lambda x: page.evaluate(x)
        
        all_ok = True
        
        # Test 1: Reset after click selection
        print("  Test 1: Reset after click selection", flush=True)
        visible = ej("""(()=>{
            const cs = window.__canvasSize;
            for(let i=0;i<state.books.length;i++){
                const b = state.books[i];
                const p = window.__screenPos(i);
                if(p[0]<0||p[0]>=cs.W||p[1]<0||p[1]>=cs.H) continue;
                return i;
            }
            return -1;
        })()""")
        if visible < 0:
            print("    FAIL: No visible book", flush=True)
            browser.close()
            return False
        pos = ej(f"window.__screenPos({visible})")
        r = ej("""(()=>{
            const rc = document.getElementById('mapCanvas').getBoundingClientRect();
            return {l:rc.left,t:rc.top,w:rc.width,h:rc.height};
        })()""")
        page.mouse.click(int(r['l'] + pos[0]), int(r['t'] + pos[1]))
        page.wait_for_timeout(1000)
        
        sel_before = ej("window.__sel")
        links_before = ej("window.__links || []")
        panel_before = ej("document.getElementById('sideContent').innerHTML")
        hash_before = ej("location.hash")
        
        print(f"    Before reset: sel={sel_before} links={len(links_before)} hash='{hash_before}'", flush=True)
        
        # Click reset button
        page.click("#zr")
        page.wait_for_timeout(500)
        
        sel_after = ej("window.__sel")
        links_after = ej("window.__links || []")
        panel_after = ej("document.getElementById('sideContent').innerHTML")
        hash_after = ej("location.hash")
        view = ej("window.__view")
        
        # Compute expected fit view
        expected_fit = ej("""(()=>{
            const f = fitScale();
            return {s: f, cx: (bounds.x0+bounds.x1)/2, cy: (bounds.y0+bounds.y1)/2};
        })()""")
        
        view_ok = (abs(view["s"] - expected_fit["s"]) < 0.01 and
                   abs(view["cx"] - expected_fit["cx"]) < 1 and
                   abs(view["cy"] - expected_fit["cy"]) < 1)
        
        reset_ok = (sel_after == -1 and 
                    len(links_after) == 0 and 
                    "Explore the map" in panel_after and
                    hash_after == "" and
                    view_ok)
        
        print(f"    After reset: sel={sel_after} links={len(links_after)} hash='{hash_after}'", flush=True)
        print(f"    Panel starts with 'Explore the map': {'Explore the map' in panel_after}", flush=True)
        print(f"    View at fit: {view_ok} (s={view['s']:.4f} expected={expected_fit['s']:.4f})", flush=True)
        print(f"    Result: {'PASS' if reset_ok else 'FAIL'}", flush=True)
        all_ok = all_ok and reset_ok
        # Test 2: Reset after neighbour click
        print("  Test 2: Reset after neighbour click", flush=True)
        if links_before:
            page.click(".list-row", timeout=5000)
            page.wait_for_timeout(1000)
            sel_before2 = ej("window.__sel")
            print(f"    After neighbour click: sel={sel_before2}", flush=True)
            
            page.click("#zr")
            page.wait_for_timeout(500)
            sel_after2 = ej("window.__sel")
            links_after2 = ej("window.__links || []")
            panel_after2 = ej("document.getElementById('sideContent').innerHTML")
            hash_after2 = ej("location.hash")
            
            reset_ok2 = (sel_after2 == -1 and len(links_after2) == 0 and 
                        "Explore the map" in panel_after2 and hash_after2 == "")
            print(f"    After reset: sel={sel_after2} links={len(links_after2)} hash='{hash_after2}'", flush=True)
            print(f"    Result: {'PASS' if reset_ok2 else 'FAIL'}", flush=True)
            all_ok = all_ok and reset_ok2
        
        # Test 3: Reset clears vibe
        print("  Test 3: Reset clears vibe", flush=True)
        page.click("#vibeQ")
        page.fill("#vibeQ", "test")
        page.click("#vibeBtn")
        page.wait_for_timeout(3000)
        vibe_before = ej("state.vibeActive")
        print(f"    Before reset: vibeActive={vibe_before}", flush=True)
        
        page.click("#zr")
        page.wait_for_timeout(500)
        vibe_after = ej("state.vibeActive")
        panel_after3 = ej("document.getElementById('sideContent').innerHTML")
        
        reset_ok3 = (vibe_after == False and "Explore the map" in panel_after3)
        print(f"    After reset: vibeActive={vibe_after}", flush=True)
        print(f"    Result: {'PASS' if reset_ok3 else 'FAIL'}", flush=True)
        all_ok = all_ok and reset_ok3
        
        print(f"  OVERALL RESULT: {'PASS' if all_ok else 'FAIL'}", flush=True)
        browser.close()
    return all_ok

if __name__ == "__main__":
    results = run(BASE_URL)
    print("\n" + "="*70)
    print("C4 RESET TEST SUMMARY", flush=True)
    print("="*70, flush=True)
    all_ok = True
    for k, v in results.items():
        print(f"  {k}: {'PASS' if v else 'FAIL'}", flush=True)
        all_ok = all_ok and v
    sys.exit(0 if all_ok else 1)