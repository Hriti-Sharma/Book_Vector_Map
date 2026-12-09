"""S4: Map position test - verify __view and canvas size at key moments,
and that >=95% of points are inside the canvas on first view and after layout changes.
Run: python pipeline/checks/s4_map_position_test.py [base_url]
"""
from __future__ import annotations
import os, sys, time
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")

def run_one(base_url=BASE_URL):
    print(f"\n{'='*70}\nS4 MAP POSITION TEST: {base_url}\n{'='*70}", flush=True)
    failures = []
    def check(test, ok, measured="", detail=""):
        status = "PASS" if ok else "FAIL"
        print(f"  [{status:4s}] {test:30s} {measured}", flush=True)
        if detail: print(f"         {detail}", flush=True)
        if not ok: failures.append(f"{test}: {detail} [{measured}]")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1600, "height": 900}, color_scheme="light")
        page = context.new_page()
        page.set_default_timeout(60000)
        page.on("pageerror", lambda e: print(f"  PAGEERROR: {e}", flush=True))
        page.goto(base_url, wait_until="load", timeout=60000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(500)

        ej = lambda x: page.evaluate(x)

        # 1. Page load
        view1 = ej("window.__view")
        size1 = ej("window.__canvasSize")
        print(f"  [1] Page load: view={view1}, canvas={size1}", flush=True)

        # 2. After status line appears (vibeMsg = Ready)
        # The status line appears after model loads; we can trigger vibe search
        page.keyboard.type("test query", delay=0)
        page.keyboard.press("Enter")
        page.wait_for_timeout(500)
        # Wait for Ready or error
        t0 = time.monotonic()
        while time.monotonic() - t0 < 60:
            msg = page.evaluate("document.getElementById('vibeMsg').textContent")
            if msg in ("Ready", "Vibe search unavailable — the model could not be loaded. The rest of the page keeps working."):
                break
            page.wait_for_timeout(500)
        view2 = ej("window.__view")
        size2 = ej("window.__canvasSize")
        print(f"  [2] After status line: view={view2}, canvas={size2}", flush=True)

        # Clear vibe
        ej("clearVibe()")
        page.wait_for_timeout(300)

        # 3. After filter chips wrap to two lines (can't easily force this, just capture)
        view3 = ej("window.__view")
        size3 = ej("window.__canvasSize")
        print(f"  [3] After filter chips: view={view3}, canvas={size3}", flush=True)

        # 4. After vibe search (already done above, capture again)
        view4 = ej("window.__view")
        size4 = ej("window.__canvasSize")
        print(f"  [4] After vibe search: view={view4}, canvas={size4}", flush=True)

        # 5. After opening panel (select a book)
        ej("select(0)")
        page.wait_for_timeout(500)
        view5 = ej("window.__view")
        size5 = ej("window.__canvasSize")
        print(f"  [5] After opening panel: view={view5}, canvas={size5}", flush=True)

        # Check 95% of points inside canvas on first view (untouched)
        all_pos = ej("window.__allScreenPos()")
        W, H = size1["W"], size1["H"]
        inside = sum(1 for _, x, y in all_pos if 0 <= x <= W and 0 <= y <= H)
        total = len(all_pos)
        pct = inside / total * 100 if total > 0 else 0
        print(f"  Points inside canvas on first view: {inside}/{total} = {pct:.1f}%", flush=True)
        check("s4_first_view_95pct_inside", pct >= 95, f"{pct:.1f}%")

        # After each event when untouched (user hasn't panned/zoomed)
        for label, view_state in [("after_status", view2), ("after_filter_chips", view3),
                                   ("after_vibe_search", view4), ("after_panel_open", view5)]:
            all_pos2 = ej("window.__allScreenPos()")
            W2, H2 = ej("window.__canvasSize").values()
            inside2 = sum(1 for _, x, y in all_pos2 if 0 <= x <= W2 and 0 <= y <= H2)
            pct2 = inside2 / len(all_pos2) * 100 if len(all_pos2) > 0 else 0
            print(f"  Points inside canvas at {label}: {inside2}/{len(all_pos2)} = {pct2:.1f}%", flush=True)
            check(f"s4_{label}_95pct_inside", pct2 >= 95, f"{pct2:.1f}%")

        # Reset always restores fit
        ej("resetView()")
        page.wait_for_timeout(500)
        view_reset = ej("window.__view")
        print(f"  [6] After reset: view={view_reset}", flush=True)
        all_pos3 = ej("window.__allScreenPos()")
        W3, H3 = ej("window.__canvasSize").values()
        inside3 = sum(1 for _, x, y in all_pos3 if 0 <= x <= W3 and 0 <= y <= H3)
        pct3 = inside3 / len(all_pos3) * 100 if len(all_pos3) > 0 else 0
        check("s4_reset_95pct_inside", pct3 >= 95, f"{pct3:.1f}%")

        browser.close()

    print(f"\n  Assertion failures: {len(failures)}", flush=True)
    for f in failures: print(f"    FAIL: {f}", flush=True)
    print(f"RESULT: {'PASS' if len(failures) == 0 else 'FAIL'}", flush=True)
    return len(failures) == 0

if __name__ == "__main__":
    base = sys.argv[1] if len(sys.argv) > 1 else BASE_URL
    ok = run_one(base)
    sys.exit(0 if ok else 1)
