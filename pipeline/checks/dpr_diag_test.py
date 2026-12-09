"""DPR diagnostic test: reproduce the blank map bug at various devicePixelRatios.
Prints canvas sizes, backing sizes, non-background pixel counts, and __pointsVisible.
Run: python pipeline/checks/dpr_diag_test.py [base_url]
"""
from __future__ import annotations
import os, sys
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")

SCENARIOS = [
    (1, 1600, 730, "light"), (1.25, 1600, 730, "light"), (1.5, 1600, 730, "light"),
    (1.75, 1600, 730, "light"), (2, 1600, 730, "light"), (2.25, 1600, 730, "light"),
    (2.5, 1600, 730, "light"), (3, 1600, 730, "light"),
    (1, 1600, 900, "light"), (2.25, 1600, 900, "light"),
    (1, 390, 844, "light"), (2.25, 390, 844, "light"),
    (2.25, 1600, 730, "dark"), (2.25, 1600, 900, "dark"),
]

def run_one(base_url=BASE_URL):
    print(f"\n{'='*70}\nDPR DIAGNOSTIC TEST: {base_url}\n{'='*70}", flush=True)
    failures = []
    def check(test, ok, measured="", detail=""):
        status = "PASS" if ok else "FAIL"
        print(f"  [{status:4s}] {test:30s} {measured}", flush=True)
        if detail: print(f"         {detail}", flush=True)
        if not ok: failures.append(f"{test}: {detail} [{measured}]")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for dpr, w, h, scheme in SCENARIOS:
            print(f"\n  -- dpr={dpr} vp={w}x{h} scheme={scheme} --", flush=True)
            context = browser.new_context(
                viewport={"width": w, "height": h},
                device_scale_factor=dpr,
                color_scheme=scheme,
            )
            page = context.new_page()
            page.set_default_timeout(60000)
            page.on("pageerror", lambda e: print(f"  PAGEERROR: {e}", flush=True))
            page.goto(base_url, wait_until="load", timeout=60000)
            page.wait_for_function("window.__mapReady === true", timeout=60000)
            page.wait_for_timeout(500)

            diag = page.evaluate("""(()=>{
                const c = document.getElementById('mapCanvas');
                const ctx = c.getContext('2d');
                return {
                    devicePixelRatio: window.devicePixelRatio,
                    cssW: c.clientWidth,
                    cssH: c.clientHeight,
                    backingW: c.width,
                    backingH: c.height,
                    WxDpr: window.devicePixelRatio * c.clientWidth,
                    HxDpr: window.devicePixelRatio * c.clientHeight,
                    pointsVisible: window.__pointsVisible || -1,
                    labelCount: window.__labelCount || -1,
                    frameCount: window.__frameProfile ? window.__frameProfile.count : -1,
                };
            })()""")
            print(f"    {diag}", flush=True)

            # Count non-background pixels
            non_bg = page.evaluate("""(()=>{
                const c = document.getElementById('mapCanvas');
                const ctx = c.getContext('2d');
                const img = ctx.getImageData(0, 0, c.width, c.height);
                const data = img.data;
                let nonBg = 0;
                const mapBg = [20, 22, 26];  // --map color #14161a
                for (let i = 0; i < data.length; i += 4) {
                    if (data[i] !== mapBg[0] || data[i+1] !== mapBg[1] || data[i+2] !== mapBg[2]) {
                        nonBg++;
                    }
                }
                return nonBg;
            })()""")
            print(f"    non-background pixels: {non_bg}", flush=True)
            check(f"dpr_{dpr}_vp_{w}x{h}_has_pixels", non_bg > 1000, f"{non_bg} pixels")

            # Save screenshot
            from pathlib import Path
            previews = Path("data/previews")
            previews.mkdir(parents=True, exist_ok=True)
            shot = previews / f"dpr_{dpr}_vp_{w}x{h}_{scheme}.png"
            page.screenshot(path=str(shot))
            print(f"    screenshot: {shot}", flush=True)

            # Real wheel zoom
            page.mouse.wheel(0, -500)
            page.wait_for_timeout(500)
            non_bg2 = page.evaluate("""(()=>{
                const c = document.getElementById('mapCanvas');
                const ctx = c.getContext('2d');
                const img = ctx.getImageData(0, 0, c.width, c.height);
                const data = img.data;
                let nonBg = 0;
                const mapBg = [20, 22, 26];
                for (let i = 0; i < data.length; i += 4) {
                    if (data[i] !== mapBg[0] || data[i+1] !== mapBg[1] || data[i+2] !== mapBg[2]) nonBg++;
                }
                return nonBg;
            })()""")
            print(f"    after wheel zoom non-bg pixels: {non_bg2}", flush=True)
            check(f"dpr_{dpr}_after_zoom_has_pixels", non_bg2 > 1000, f"{non_bg2} pixels")

            context.close()

        browser.close()

    print(f"\n  Assertion failures: {len(failures)}", flush=True)
    for f in failures: print(f"    FAIL: {f}", flush=True)
    print(f"RESULT: {'PASS' if len(failures) == 0 else 'FAIL'}", flush=True)
    return len(failures) == 0

if __name__ == "__main__":
    base = sys.argv[1] if len(sys.argv) > 1 else BASE_URL
    ok = run_one(base)
    sys.exit(0 if ok else 1)
