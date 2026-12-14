"""C2: Genre filter test - real clicks on genre chips, verify mask counts."""
from __future__ import annotations
import os, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8001/web/index.html")
SCHEMES = ("light", "dark")
VIEWPORTS = {
    "1600x900": {"width": 1600, "height": 900},
    "390x844":  {"width": 390,  "height": 844},
}

def run(base_url):
    results = {}
    for scheme in SCHEMES:
        for vp_name, vp in VIEWPORTS.items():
            try:
                ok = run_filter_test(base_url, scheme, vp_name, vp["width"], vp["height"])
            except Exception as e:
                print(f"  RESULT: FAIL (exception: {type(e).__name__})", flush=True)
                ok = False
            key = f"filters_{scheme}_{vp_name}"
            results[key] = ok
            time.sleep(0.5)  # prevent browser startup conflicts
    return results

def run_filter_test(base_url, scheme, vp_name, vp_w, vp_h):
    print(f"\n{'='*70}")
    print(f"C2 FILTER TEST: scheme={scheme} viewport={vp_name}", flush=True)
    print(f"{'='*70}", flush=True)
    mobile = vp_w < 760
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width":vp_w,"height":vp_h}, device_scale_factor=1, color_scheme=scheme, has_touch=mobile)
        page = context.new_page()
        page.goto(base_url, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true && window.__pointsVisible > 1000", timeout=30000)
        page.wait_for_timeout(500)
        ej = lambda x: page.evaluate(x)
        
        def get_visible_count():
            return ej("state.visibleCount")
        
        def get_count_text():
            return ej("document.getElementById('filtersCount').textContent")
        
        def get_selected_genres():
            return ej("Array.from(state.selectedGenres)")
        
        def open_filters_if_mobile():
            if mobile:
                page.click("#filtersBtn")
                page.wait_for_timeout(200)
        
        def close_filters_if_mobile():
            if mobile:
                page.click("#mapCanvas", position={"x": 100, "y": 100})
                page.wait_for_timeout(200)
        
        def click_chip(genre_name):
            open_filters_if_mobile()
            page.wait_for_timeout(200)
            try:
                page.click(f".chip:has-text('{genre_name}')", timeout=5000)
            except:
                page.click(f"#sheetChips .chip:has-text('{genre_name}')", timeout=5000)
            page.wait_for_timeout(300)
            close_filters_if_mobile()
        
        # Initial state
        initial_count = get_visible_count()
        initial_text = get_count_text()
        print(f"  Initial: count={initial_count} text='{initial_text}'", flush=True)
        
        # Step 1: Select Fantasy
        click_chip("Fantasy")
        page.wait_for_timeout(300)
        count_fantasy = get_visible_count()
        text_fantasy = get_count_text()
        selected = get_selected_genres()
        print(f"  After Fantasy: count={count_fantasy} text='{text_fantasy}' selected={selected}", flush=True)
        
        # Step 2: Add Sci-Fi
        click_chip("Sci-Fi")
        page.wait_for_timeout(300)
        count_both = get_visible_count()
        text_both = get_count_text()
        selected = get_selected_genres()
        print(f"  After +Sci-Fi: count={count_both} text='{text_both}' selected={selected}", flush=True)
        
        # Step 3: Deselect both (click Fantasy again to remove, then Sci-Fi)
        click_chip("Fantasy")
        page.wait_for_timeout(300)
        count_after_fantasy_removed = get_visible_count()
        print(f"  After -Fantasy: count={count_after_fantasy_removed}", flush=True)
        
        click_chip("Sci-Fi")
        page.wait_for_timeout(300)
        count_none = get_visible_count()
        text_none = get_count_text()
        selected = get_selected_genres()
        print(f"  After -Sci-Fi: count={count_none} text='{text_none}' selected={selected}", flush=True)
        
        # Step 4: Hide children's books
        # Find and click the switch
        page.click(".switch")
        page.wait_for_timeout(300)
        count_no_children = get_visible_count()
        text_no_children = get_count_text()
        print(f"  After Hide Children: count={count_no_children} text='{text_no_children}'", flush=True)
        
        # Step 5: Show all
        page.click(".showall")
        page.wait_for_timeout(300)
        count_showall = get_visible_count()
        text_showall = get_count_text()
        selected = get_selected_genres()
        print(f"  After Show All: count={count_showall} text='{text_showall}' selected={selected}", flush=True)
        
        # Checks
        ok = True
        # Fantasy should show fewer books than all
        if count_fantasy >= initial_count:
            print(f"  FAIL: Fantasy count {count_fantasy} >= initial {initial_count}", flush=True)
            ok = False
        # Sci-Fi + Fantasy (union) should be >= Fantasy alone
        if count_both < count_fantasy:
            print(f"  FAIL: Both count {count_both} < Fantasy {count_fantasy}", flush=True)
            ok = False
        # Deselect all should restore initial count
        if count_none != initial_count:
            print(f"  FAIL: None count {count_none} != initial {initial_count}", flush=True)
            ok = False
        # Show all should restore initial count
        if count_showall != initial_count:
            print(f"  FAIL: Show all count {count_showall} != initial {initial_count}", flush=True)
            ok = False
        
        print(f"  RESULT: {'PASS' if ok else 'FAIL'}", flush=True)
        browser.close()
    return ok

if __name__ == "__main__":
    results = run(BASE_URL)
    print("\n" + "="*70)
    print("C2 FILTER TEST SUMMARY", flush=True)
    print("="*70, flush=True)
    all_ok = True
    for k, v in results.items():
        print(f"  {k}: {'PASS' if v else 'FAIL'}", flush=True)
        all_ok = all_ok and v
    sys.exit(0 if all_ok else 1)