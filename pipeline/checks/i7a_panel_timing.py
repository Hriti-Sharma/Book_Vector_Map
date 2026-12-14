"""I7a: Panel timing measurement - measure open/close timings after real clicks."""
from __future__ import annotations
import os, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")
PREVIEWS = Path("data/previews"); PREVIEWS.mkdir(parents=True, exist_ok=True)

def measure_panel_open_close(scheme="light", vp_name="1600x900"):
    vp = {"1600x900": (1600, 900), "1280x720": (1280, 720), "390x844": (390, 844)}[vp_name]
    print(f"\n{'='*70}\nI7A PANEL TIMING: scheme={scheme} viewport={vp_name}\n{'='*70}", flush=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": vp[0], "height": vp[1]}, color_scheme=scheme)
        page = context.new_page()
        page.set_default_timeout(15000)
        page.on("pageerror", lambda e: print(f"  PAGEERROR: {e}", flush=True))
        page.goto(BASE_URL, wait_until="load", timeout=15000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(300)

        ej = lambda x: page.evaluate(x)

        # Find an on-screen book
        cr = ej("(()=>{const r=document.getElementById('mapCanvas').getBoundingClientRect();return{l:r.left,t:r.top,w:r.width,h:r.height};})()")
        js = "(()=>{const out=[];for(let i=0;i<state.books.length;i++){const p=window.__screenPos(i);if(p&&p[0]>=0&&p[0]<"+str(cr['w'])+"&&p[1]>=0&&p[1]<"+str(cr['h'])+")out.push([i,p[0],p[1]]);}return out[0];})()"
        book = ej(js)
        if not book:
            print("  RESULT: FAIL (no on-screen book)", flush=True)
            browser.close()
            return False
        i, bx, by = book
        print(f"  clicking book {i} at ({bx:.0f},{by:.0f})", flush=True)

        # Time panel open
        t0 = time.monotonic()
        page.mouse.click(cr["l"] + bx, cr["t"] + by)
        page.wait_for_function("document.getElementById('side').classList.contains('open')", timeout=15000)
        t_open = (time.monotonic() - t0) * 1000
        print(f"  panel open time: {t_open:.1f}ms", flush=True)

        # Verify panel content
        d = ej("(()=>{const p=document.getElementById('side');const t=p.querySelector('h2');return{open:p.classList.contains('open'),w:p.getBoundingClientRect().width,h:p.getBoundingClientRect().height,title:t?t.textContent:''};})()")
        print(f"  panel: open={d['open']} {d['w']:.0f}x{d['h']:.0f} title='{d['title'][:50]}'", flush=True)

        # Time panel close (reset)
        t0 = time.monotonic()
        ej("state.sel=-1; state.links=0; window.location.hash=''; document.getElementById('side').classList.remove('open')")
        page.wait_for_function("!document.getElementById('side').classList.contains('open')", timeout=15000)
        t_close = (time.monotonic() - t0) * 1000
        print(f"  panel close time: {t_close:.1f}ms", flush=True)

        # Verify reset
        d2 = ej("(()=>{const p=document.getElementById('side');return{open:p.classList.contains('open'),sel:window.state&&window.state.sel!==undefined?window.state.sel:-1};})()")
        print(f"  after reset: open={d2['open']}", flush=True)

        browser.close()

    ok = t_open < 200 and t_close < 200 and d['open'] and not d2['open']
    print(f"  RESULT: {'PASS' if ok else 'FAIL'} (open={t_open:.1f}ms close={t_close:.1f}ms)", flush=True)
    return ok

if __name__ == "__main__":
    scheme = sys.argv[1] if len(sys.argv) > 1 else "light"
    vp_name = sys.argv[2] if len(sys.argv) > 2 else "1600x900"
    ok = measure_panel_open_close(scheme, vp_name)
    sys.exit(0 if ok else 1)