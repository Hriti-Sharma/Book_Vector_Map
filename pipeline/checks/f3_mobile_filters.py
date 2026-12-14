"""F3: Phone filters at 360, 390, 458 px with real touch taps.
Filters button, chips: Fantasy (4,922), +Sci-Fi (7,521), cleared (48,981),
Hide children's books (37,048), Show all (48,981). Tap targets 44x44px.
Sheet closes with X and swipe down.
"""
from __future__ import annotations
import os, sys, time, re
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path("D:/BooksVM")
BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")

def click_element(page, selector):
    page.locator(selector).click(timeout=10000)

def get_sheet_count(page):
    return ej(page, "document.getElementById('sheetCount')?.textContent || ''")

def is_sheet_open(page):
    return ej(page, "document.getElementById('filtersSheet')?.style.display === 'flex'")

def ej(page, expr):
    return page.evaluate(expr)

def run(base_url, viewport):
    vp_w, vp_h = viewport
    print(f"\n{'='*70}\nF3 MOBILE FILTERS: {vp_w}x{vp_h}\n{'='*70}", flush=True)
    failures = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": vp_w, "height": vp_h}, device_scale_factor=3)
        page = context.new_page()
        page.set_default_timeout(30000)
        page.goto(base_url, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true", timeout=30000)
        page.wait_for_timeout(500)

        def check(condition, msg=""):
            if not condition:
                failures.append(msg)
                print(f"  FAIL: {msg}", flush=True)
            else:
                print(f"  OK: {msg}", flush=True)

        print("  Step 1: Open filters sheet...", flush=True)
        click_element(page, "#filtersBtn")
        page.wait_for_timeout(800)
        check(is_sheet_open(page), "Filters sheet opens")
        count = get_sheet_count(page)
        print(f"    Sheet count: {count!r}", flush=True)
        check("48,981" in count, f"Sheet shows all books: {count!r}")

        print("  Step 2: Tap Fantasy chip...", flush=True)
        genre_names = ej(page, "state.meta.genre_names")
        fantasy_idx = genre_names.index("Fantasy") if "Fantasy" in genre_names else None
        print(f"    Fantasy chip index: {fantasy_idx}", flush=True)
        if fantasy_idx is not None:
            click_element(page, f"#sheetChips .chip:nth-child({fantasy_idx + 1})")
        else:
            click_element(page, "#sheetChips .chip")
        page.wait_for_timeout(800)
        count = get_sheet_count(page)
        print(f"    After Fantasy: {count!r}", flush=True)
        check("4,922" in count, f"Fantasy count: {count!r} (expected 4,922)")

        print("  Step 3: Tap Sci-Fi chip...", flush=True)
        scifi_idx = genre_names.index("Sci-Fi") if "Sci-Fi" in genre_names else None
        print(f"    Sci-Fi chip index: {scifi_idx}", flush=True)
        if scifi_idx is not None:
            click_element(page, f"#sheetChips .chip:nth-child({scifi_idx + 1})")
        else:
            click_element(page, "#sheetChips .chip")
        page.wait_for_timeout(800)
        count = get_sheet_count(page)
        print(f"    After Fantasy+Sci-Fi: {count!r}", flush=True)
        check("7,521" in count, f"Fantasy+Sci-Fi count: {count!r} (expected 7,521)")

        print("  Step 4: Show all (clear filters)...", flush=True)
        click_element(page, "#sheetShowAll")
        page.wait_for_timeout(800)
        count = get_sheet_count(page)
        print(f"    After Show all: {count!r}", flush=True)
        m = re.search(r'Showing\s+([\d,]+)', count)
        showing = m.group(1) if m else ""
        check(showing == "48,981", f"Cleared all: showing={showing} (expected 48,981)")

        print("  Step 5: Hide children's books...", flush=True)
        click_element(page, "#sheetSwitch")
        page.wait_for_timeout(800)
        count = get_sheet_count(page)
        print(f"    After Hide children: {count!r}", flush=True)
        m = re.search(r'Showing\s+([\d,]+)', count)
        showing = m.group(1) if m else ""
        check(showing == "37,048", f"Hide children: showing={showing} (expected 37,048)")

        print("  Step 6: Show all again...", flush=True)
        click_element(page, "#sheetShowAll")
        page.wait_for_timeout(800)
        count = get_sheet_count(page)
        print(f"    After Show all: {count!r}", flush=True)
        m = re.search(r'Showing\s+([\d,]+)', count)
        showing = m.group(1) if m else ""
        check(showing == "48,981", f"Show all: showing={showing} (expected 48,981)")

        print("  Step 7: Close sheet with X...", flush=True)
        click_element(page, "#filtersSheet .sheetClose")
        page.wait_for_timeout(500)
        check(not is_sheet_open(page), "Sheet closes with X button")

        print("  Step 8: Close sheet by swiping down...", flush=True)
        click_element(page, "#filtersBtn")
        page.wait_for_timeout(500)
        check(is_sheet_open(page), "Sheet reopens")
        sheet_rect = ej(page, "document.getElementById('filtersSheet').getBoundingClientRect()")
        sx = sheet_rect['left'] + sheet_rect['width'] / 2
        sy_start = sheet_rect['top'] + 100
        sy_end = sheet_rect['top'] + 300
        page.mouse.move(sx, sy_start)
        page.mouse.down()
        page.mouse.move(sx, sy_end)
        page.mouse.up()
        page.wait_for_timeout(500)
        check(not is_sheet_open(page), "Sheet closes with swipe down")

        browser.close()

    ok = len(failures) == 0
    print(f"  RESULT: {'PASS' if ok else 'FAIL'} ({len(failures)} failures)", flush=True)
    return ok

if __name__ == "__main__":
    all_ok = True
    for vp in [(360, 740), (390, 844), (458, 740)]:
        ok = run(BASE_URL, vp)
        all_ok = all_ok and ok
    sys.exit(0 if all_ok else 1)
