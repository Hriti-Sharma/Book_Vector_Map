"""S3: Phone view test - touch emulation at 360x740, 390x844, 458x740.
Tests bottom sheet open/close, header height, map height, no horizontal overflow.
Run: python pipeline/checks/s3_phone_test.py [base_url]
"""
from __future__ import annotations
import os, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")
PREVIEWS = Path("data/previews")
PREVIEWS.mkdir(parents=True, exist_ok=True)

VIEWPORTS = [
    {"name": "360x740", "w": 360, "h": 740},
    {"name": "390x844", "w": 390, "h": 844},
    {"name": "458x740", "w": 458, "h": 740},
]

def run_one(base_url=BASE_URL):
    print(f"\n{'='*70}\nS3 PHONE VIEW TEST: {base_url}\n{'='*70}", flush=True)
    failures = []
    def check(test, ok, measured="", detail=""):
        status = "PASS" if ok else "FAIL"
        print(f"  [{status:4s}] {test:30s} {measured}", flush=True)
        if detail: print(f"         {detail}", flush=True)
        if not ok: failures.append(f"{test}: {detail} [{measured}]")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for vp in VIEWPORTS:
            print(f"\n  -- {vp['name']} --", flush=True)
            context = browser.new_context(
                viewport={"width": vp["w"], "height": vp["h"]},
                color_scheme="light",
                has_touch=True,
            )
            page = context.new_page()
            page.set_default_timeout(30000)
            page.on("pageerror", lambda e: print(f"  PAGEERROR: {e}", flush=True))
            page.goto(base_url, wait_until="load", timeout=30000)
            page.wait_for_function("window.__mapReady === true", timeout=60000)
            page.wait_for_timeout(500)

            ej = lambda x: page.evaluate(x)

            # Header height
            header_h = ej("document.querySelector('header').getBoundingClientRect().height")
            print(f"    header height: {header_h}px", flush=True)
            check(f"{vp['name']}_header_le_130", header_h <= 130, f"{header_h}px")

            # No horizontal overflow
            sw = ej("document.documentElement.scrollWidth")
            cw = ej("document.documentElement.clientWidth")
            print(f"    scrollWidth={sw} clientWidth={cw}", flush=True)
            check(f"{vp['name']}_no_h_overflow", sw <= cw, f"scroll={sw} client={cw}")

            # Map height (sheet closed)
            map_h_closed = ej("document.getElementById('mapCanvas').getBoundingClientRect().height")
            vp_h = vp["h"]
            print(f"    map height (closed): {map_h_closed}px ({map_h_closed/vp_h*100:.0f}% of vp)", flush=True)
            check(f"{vp['name']}_map_60pct_closed", map_h_closed >= vp_h * 0.6, f"{map_h_closed/vp_h*100:.0f}%")

            # Find a book to tap - select first visible book
            ej("select(0)")
            page.wait_for_timeout(500)

            # Sheet should be open on mobile
            sheet_open = ej("document.getElementById('side').classList.contains('open')")
            print(f"    sheet open: {sheet_open}", flush=True)
            check(f"{vp['name']}_sheet_open_after_select", sheet_open, f"sheet_open={sheet_open}")

            # Sheet height (open)
            sheet_h_open = ej("document.getElementById('side').getBoundingClientRect().height")
            print(f"    sheet height (open): {sheet_h_open}px ({sheet_h_open/vp_h*100:.0f}% of vp)", flush=True)
            check(f"{vp['name']}_sheet_le_40pct_open", sheet_h_open <= vp_h * 0.4 + 2, f"{sheet_h_open/vp_h*100:.1f}%")

            # Map height (sheet open)
            map_h_open = ej("document.getElementById('mapCanvas').getBoundingClientRect().height")
            print(f"    map height (open): {map_h_open}px ({map_h_open/vp_h*100:.0f}% of vp)", flush=True)
            check(f"{vp['name']}_map_40pct_open", map_h_open >= vp_h * 0.4, f"{map_h_open/vp_h*100:.0f}%")

            # Close with x button on bottom sheet
            x_btn = page.locator("#side .sheetClose")
            if x_btn.count() > 0:
                x_btn.first.click()
                page.wait_for_timeout(300)
                sheet_open_after = ej("document.getElementById('side').classList.contains('open')")
                check(f"{vp['name']}_close_with_x", not sheet_open_after, f"sheet_open={sheet_open_after}")
            else:
                check(f"{vp['name']}_close_with_x", False, "no x button found")

            # Reopen sheet
            ej("select(0)")
            page.wait_for_timeout(500)

            # Close by tapping map outside points (tap on canvas)
            page.mouse.click(vp["w"] // 2, vp["h"] // 2)
            page.wait_for_timeout(300)
            sheet_open_after_tap = ej("document.getElementById('side').classList.contains('open')")
            check(f"{vp['name']}_close_on_map_tap", not sheet_open_after_tap, f"sheet_open={sheet_open_after_tap}")

            # Save screenshot
            shot = PREVIEWS / f"phone_{vp['name']}.png"
            page.screenshot(path=str(shot))
            print(f"    screenshot saved: {shot}", flush=True)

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
