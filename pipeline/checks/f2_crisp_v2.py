"""A9: Crisp dot measurement - isolated dots at dsf 1 and 2.25."""
from __future__ import annotations
import os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
import numpy as np

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")
PREVIEWS = Path("data/previews"); PREVIEWS.mkdir(parents=True, exist_ok=True)

JS_VISIBLE = "(()=>{const cs=window.__canvasSize;const out=[];for(let i=0;i<state.books.length;i++){const p=window.__screenPos(i);if(p&&p[0]>=0&&p[0]<cs.W&&p[1]>=0&&p[1]<cs.H) out.push(i);}return out;})()"

def measure_dot_crispness(scheme="light", vp_name="1600x900", dsf=1.0):
    vp = {"1600x900": (1600, 900), "390x844": (390, 844)}[vp_name]
    print(f"\n{'='*70}\nF2_CRISP_V2: scheme={scheme} vp={vp_name} dsf={dsf}\n{'='*70}", flush=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": vp[0], "height": vp[1]},
            device_scale_factor=dsf,
            color_scheme=scheme
        )
        page = context.new_page()
        page.set_default_timeout(15000)
        page.on("pageerror", lambda e: print(f"  PAGEERROR: {e}", flush=True))
        page.goto(BASE_URL, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(1000)

        ej = lambda x: page.evaluate(x)
        def canvas_rect():
            return ej("(()=>{const r=document.getElementById('mapCanvas').getBoundingClientRect();return{l:r.left,t:r.top,w:r.width,h:r.height};})()")
        def screen_pos(i):
            return ej(f"window.__screenPos({i})")

        cr = canvas_rect()
        visible = ej(JS_VISIBLE)

        for bi in visible[:20]:
            pos = screen_pos(bi)
            if pos:
                r = canvas_rect()
                page.mouse.click(int(r["l"]+pos[0]), int(r["t"]+pos[1]))
                page.wait_for_timeout(100)

        isolated = []
        for bi in visible:
            pos = screen_pos(bi)
            if not pos: continue
            is_iso = True
            for bj in visible:
                if bj == bi: continue
                pos2 = screen_pos(bj)
                if pos2 and abs(pos[0]-pos2[0]) < 8 and abs(pos[1]-pos2[1]) < 8:
                    is_iso = False
                    break
            if is_iso:
                isolated.append(bi)
            if len(isolated) >= 20:
                break

        print(f"  Found {len(isolated)} isolated dots", flush=True)

        results = []
        for bi in isolated[:20]:
            pos = screen_pos(bi)
            if not pos: continue
            r = canvas_rect()
            px, py = int(r["l"]+pos[0]), int(r["t"]+pos[1])

            crop_size = 40
            page.screenshot(path=str(PREVIEWS / f"f2_crisp_dot_{bi}.png"),
                          clip={"x": px-crop_size//2, "y": py-crop_size//2,
                                "width": crop_size, "height": crop_size})

            img = Image.open(PREVIEWS / f"f2_crisp_dot_{bi}.png").convert("RGB")
            arr = np.array(img)
            gray = arr.mean(axis=2)
            mask = gray < 200
            ys, xs = np.where(mask)

            if len(xs) == 0:
                results.append((bi, 0, 0, 0, False))
                continue

            dot_w = xs.max() - xs.min() + 1
            dot_h = ys.max() - ys.min() + 1

            dot_region = arr[ys.min():ys.max()+1, xs.min():xs.max()+1]
            dot_gray = dot_region.mean(axis=2)
            blended = ((dot_gray > 40) & (dot_gray < 200)).sum()
            total_dot = (dot_gray > 40).sum()
            blend_share = blended / max(total_dot, 1)

            ok = (2 <= dot_w <= 10 and 2 <= dot_h <= 10 and blend_share < 0.25)
            results.append((bi, dot_w, dot_h, blend_share, ok))
            print(f"  dot {bi}: {dot_w}x{dot_h} CSS px, blend={blend_share:.1%} {'OK' if ok else 'FAIL'}", flush=True)

        browser.close()

    ok_all = all(r[4] for r in results) if results else False
    n_ok = sum(1 for r in results if r[4])
    print(f"\n  Results: {n_ok}/{len(results)} dots passed", flush=True)
    if results:
        print(f"  Width range: {min(r[1] for r in results)}-{max(r[1] for r in results)} CSS px", flush=True)
        print(f"  Height range: {min(r[2] for r in results)}-{max(r[2] for r in results)} CSS px", flush=True)
        print(f"  Blend share range: {min(r[3] for r in results):.1%}-{max(r[3] for r in results):.1%}", flush=True)
    print(f"  RESULT: {'PASS' if ok_all else 'FAIL'}", flush=True)
    return ok_all

if __name__ == "__main__":
    scheme = sys.argv[1] if len(sys.argv) > 1 else "light"
    vp_name = sys.argv[2] if len(sys.argv) > 2 else "1600x900"
    dsf = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0
    ok = measure_dot_crispness(scheme, vp_name, dsf)
    sys.exit(0 if ok else 1)
