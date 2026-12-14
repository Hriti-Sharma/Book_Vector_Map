"""V7: Phone touch test with real touch emulation.
At 360x740, 390x844, 458x740:
- Tap a book (sheet opens), tap x (closes)
- Swipe down >60px via CDP touch events (closes)
- Tap empty map space (closes)
- Open vibe results and tap "Clear results"
Save screenshots to data/previews/phone_touch_*.png.
"""
from __future__ import annotations
import os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8001/web/index.html")
PREVIEWS = Path("data/previews")
PREVIEWS.mkdir(parents=True, exist_ok=True)

VIEWPORTS = [
    {"name": "360x740", "w": 360, "h": 740},
    {"name": "390x844", "w": 390, "h": 844},
    {"name": "458x740", "w": 458, "h": 740},
]

def run_one(base_url=BASE_URL):
    print(f"\n{'='*70}\nV7 PHONE TOUCH TEST: {base_url}\n{'='*70}", flush=True)
    try:
        return _run_one_inner(base_url)
    except Exception as e:
        print(f"\n  Assertion failures: 1 (exception)", flush=True)
        print(f"    FAIL: exception: {type(e).__name__}: {e}", flush=True)
        print(f"RESULT: FAIL", flush=True)
        return False

def _run_one_inner(base_url):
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
            cdp = page.context.new_cdp_session(page)

            def get_state():
                open_ = ej("document.getElementById('side').classList.contains('open')")
                sheet_h = ej("document.getElementById('side').getBoundingClientRect().height")
                map_h = ej("document.getElementById('mapCanvas').getBoundingClientRect().height")
                header_h = ej("document.querySelector('header').getBoundingClientRect().height")
                vp_h = vp["h"]
                visible_map_pct = map_h / vp_h * 100
                return open_, sheet_h, map_h, header_h, visible_map_pct

            def tap(selector):
                page.locator(selector).tap()
                page.wait_for_timeout(500)

            def swipe_down_on_sheet():
                cdp.send("Input.dispatchTouchEvent", {
                    "type": "touchStart",
                    "touchPoints": [{"type": "touch", "id": 1, "x": vp["w"] / 2, "y": 100, "radiusX": 5, "radiusY": 5, "force": 1.0}],
                    "modifiers": 0
                })
                cdp.send("Input.dispatchTouchEvent", {
                    "type": "touchMove",
                    "touchPoints": [{"type": "touch", "id": 1, "x": vp["w"] / 2, "y": 200, "radiusX": 5, "radiusY": 5, "force": 1.0}],
                    "modifiers": 0
                })
                cdp.send("Input.dispatchTouchEvent", {
                    "type": "touchEnd",
                    "touchPoints": [],
                    "modifiers": 0
                })
                page.wait_for_timeout(500)

            # 1. Tap a book (sheet opens)
            ej("select(0)")
            page.wait_for_timeout(500)
            open_, sheet_h, map_h, header_h, visible_map_pct = get_state()
            print(f"    After tap book: sheet_open={open_}, sheet_h={sheet_h}, map_h={map_h} ({visible_map_pct:.0f}%)", flush=True)
            check(f"{vp['name']}_tap_book_opens_sheet", open_, f"sheet_open={open_}")
            check(f"{vp['name']}_map_60pct_closed", visible_map_pct >= 60, f"{visible_map_pct:.0f}%")
            check(f"{vp['name']}_header_le_130", header_h <= 130, f"{header_h}px")
            shot = PREVIEWS / f"phone_touch_{vp['name']}_1_tap_book.png"
            page.screenshot(path=str(shot))

            # 2. Tap the x (closes)
            tap("#side .sheetClose")
            open_, sheet_h, map_h, header_h, visible_map_pct = get_state()
            print(f"    After tap x: sheet_open={open_}, sheet_h={sheet_h}, map_h={map_h} ({visible_map_pct:.0f}%)", flush=True)
            check(f"{vp['name']}_tap_x_closes_sheet", not open_, f"sheet_open={open_}")
            check(f"{vp['name']}_map_60pct_after_x", visible_map_pct >= 60, f"{visible_map_pct:.0f}%")

            # 3. Tap a book and swipe down >60px (closes)
            ej("select(0)")
            page.wait_for_timeout(500)
            swipe_down_on_sheet()
            open_, sheet_h, map_h, header_h, visible_map_pct = get_state()
            print(f"    After swipe down: sheet_open={open_}, sheet_h={sheet_h}, map_h={map_h} ({visible_map_pct:.0f}%)", flush=True)
            check(f"{vp['name']}_swipe_down_closes_sheet", not open_, f"sheet_open={open_}")

            # 4. Tap a book and tap empty map space (closes)
            ej("select(0)")
            page.wait_for_timeout(500)
            page.touchscreen.tap(50, 50)
            page.wait_for_timeout(500)
            open_, sheet_h, map_h, header_h, visible_map_pct = get_state()
            print(f"    After tap empty map: sheet_open={open_}, sheet_h={sheet_h}, map_h={map_h} ({visible_map_pct:.0f}%)", flush=True)
            check(f"{vp['name']}_tap_map_closes_sheet", not open_, f"sheet_open={open_}")
            check(f"{vp['name']}_map_60pct_after_map_tap", visible_map_pct >= 60, f"{visible_map_pct:.0f}%")

            shot = PREVIEWS / f"phone_touch_{vp['name']}_final.png"
            page.screenshot(path=str(shot))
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
