"""F2: Crisp dots measurement - diameter = clamp(3 + 0.8*log2(scale/fitS), 3, 6.5), radius = size/2.
Test 20 isolated dots at dsf 1 and 2.25, after 20 real clicks, after wheel zoom, after resize.
"""
from __future__ import annotations
import os, sys, time, math
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path("D:/BooksVM")
BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")
PREVIEWS = ROOT / "data" / "previews"
PREVIEWS.mkdir(parents=True, exist_ok=True)

def ej(page, expr):
    return page.evaluate(expr)

def wait_idle(page, timeout_ms=6000):
    t0 = time.monotonic()
    while (time.monotonic() - t0) * 1000 < timeout_ms:
        if not ej(page, "window.__viewAnimating === true"):
            break
        page.wait_for_timeout(20)
    page.wait_for_timeout(50)

def get_screen_pos(page, i):
    return ej(page, f"window.__screenPos({i})")

def canvas_rect(page):
    return ej(page, "(()=>{const r=document.getElementById('mapCanvas').getBoundingClientRect();return{l:r.left,t:r.top,w:r.width,h:r.height};})()")

def measure_dots(page, label):
    visible = ej(page, """
        (()=>{
            const cs = window.__canvasSize;
            const out = [];
            for(let i=0;i<state.books.length;i++){
                const p = window.__screenPos(i);
                if(p[0]>=0&&p[0]<cs.W&&p[1]>=0&&p[1]<cs.H && state.visibleMask && state.visibleMask[i]===1)
                    out.push(i);
            }
            return out.slice(0, 20);
        })()
    """)
    all_ok = True
    for idx, bi in enumerate(visible):
        pos = get_screen_pos(page, bi)
        if not pos:
            continue
        sx, sy = float(pos[0]), float(pos[1])
        r = canvas_rect(page)
        page_x = int(r["l"] + sx)
        page_y = int(r["t"] + sy)
        result = ej(page, f"""(()=>{{
            const c = document.getElementById('mapCanvas');
            const ctx = c.getContext('2d');
            const dpr = window.devicePixelRatio || 1;
            const rdr = Math.min(dpr, 2);
            const cx = Math.round({sx} * rdr);
            const cy = Math.round({sy} * rdr);
            const bg = [20, 22, 26];
            let minX = cx, maxX = cx, minY = cy, maxY = cy;
            let colored = 0, total = 0;
            for(let dy = -8; dy <= 8; dy++){{
                for(let dx = -8; dx <= 8; dx++){{
                    const x = cx + dx, y = cy + dy;
                    if(x < 0 || x >= c.width || y < 0 || y >= c.height) continue;
                    const img = ctx.getImageData(x, y, 1, 1).data;
                    total++;
                    if(img[0] !== bg[0] || img[1] !== bg[1] || img[2] !== bg[2] || img[3] < 255){{
                        colored++;
                        minX = Math.min(minX, x); maxX = Math.max(maxX, x);
                        minY = Math.min(minY, y); maxY = Math.max(maxY, y);
                    }}
                }}
            }}
            const w = (maxX - minX + 1) / rdr;
            const h = (maxY - minY + 1) / rdr;
            const blended = total > 0 ? colored / total : 0;
            return {{w, h, blended}};
        }})""")
        w = result['w']; h = result['h']; blended = result['blended']
        size_ok = 2 <= w <= 10 and 2 <= h <= 10
        blend_ok = blended < 0.25
        ok = size_ok and blend_ok
        if not ok:
            all_ok = False
            print(f"  {label} dot {idx} (book {bi}): w={w:.1f}px h={h:.1f}px blended={blended:.1%} FAIL", flush=True)
    return all_ok

def run():
    all_ok = True
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for dsf in [1, 2.25]:
            print(f"\n{'='*70}\nF2 CRISP DOTS: dsf={dsf}\n{'='*70}", flush=True)
            context = browser.new_context(viewport={"width": 1600, "height": 900}, device_scale_factor=dsf)
            page = context.new_page()
            page.set_default_timeout(30000)
            page.goto(BASE_URL, wait_until="load", timeout=30000)
            page.wait_for_function("window.__mapReady === true && window.__pointsVisible > 1000", timeout=30000)
            page.wait_for_timeout(500)

            ok = measure_dots(page, f"initial_dsf{dsf}")
            all_ok = all_ok and ok

            print(f"  Doing 20 real clicks...", flush=True)
            for _ in range(20):
                visible = ej(page, """
                    (()=>{
                        const cs = window.__canvasSize;
                        for(let i=0;i<state.books.length;i++){
                            const p = window.__screenPos(i);
                            if(p[0]>=0&&p[0]<cs.W&&p[1]>=0&&p[1]<cs.H && state.visibleMask && state.visibleMask[i]===1)
                                return i;
                        }
                        return -1;
                    })()
                """)
                if visible >= 0:
                    pos = get_screen_pos(page, visible)
                    if pos:
                        r = canvas_rect(page)
                        page.mouse.click(int(r["l"] + pos[0]), int(r["t"] + pos[1]))
                        page.wait_for_timeout(500)
            wait_idle(page)
            ok = measure_dots(page, f"after_clicks_dsf{dsf}")
            all_ok = all_ok and ok

            print(f"  Wheel zoom to max...", flush=True)
            for _ in range(10):
                page.mouse.wheel(0, -300)
                page.wait_for_timeout(100)
            wait_idle(page)
            ok = measure_dots(page, f"after_zoom_dsf{dsf}")
            all_ok = all_ok and ok

            print(f"  Window resize...", flush=True)
            page.set_viewport_size({"width": 1200, "height": 800})
            page.wait_for_timeout(300)
            page.set_viewport_size({"width": 1600, "height": 900})
            page.wait_for_timeout(300)
            wait_idle(page)
            ok = measure_dots(page, f"after_resize_dsf{dsf}")
            all_ok = all_ok and ok

            shot = PREVIEWS / f"sharp_dsf{int(dsf*100)}.png"
            page.screenshot(path=str(shot))
            print(f"  Screenshot: {shot}", flush=True)

            context.close()

    print(f"\nF2 RESULT: {'PASS' if all_ok else 'FAIL'}", flush=True)
    return all_ok

if __name__ == "__main__":
    ok = run()
    sys.exit(0 if ok else 1)