"""N6: Coarse region labels from data/web/region_names.json with fallback to the
automatic label for any missing id. Prints the labels the page draws at 3 zoom
levels: fit view (fine labels), view.s=1.0 (coarse region labels), and zoomed in
(fine labels + selected book label).
"""
from __future__ import annotations
import json, os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")

def run_one():
    print(f"\n{'='*70}\nN6 REGION LABELS: {BASE_URL}\n{'='*70}", flush=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1600, "height": 900}, color_scheme="light")
        page = context.new_page()
        page.set_default_timeout(15000)
        page.on("console", lambda m: None if m.type != "error" else print(f"  CONSOLE [{m.type}] {m.text[:160]}", flush=True))
        page.on("pageerror", lambda e: print(f"  PAGEERROR: {e}", flush=True))
        page.goto(BASE_URL, wait_until="load", timeout=15000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(300)
        ej = lambda x: page.evaluate(x)

        rn = ej("state.regionNames")
        print(f"region_names loaded: {rn is not None}")
        if rn:
            print(f"coarse names: {len(rn.get('coarse', {}))} entries")
            print(f"fine names: {len(rn.get('fine', {}))} entries")
        cc = ej("state.coarseCounts")
        print(f"coarse clusters in data: {len(cc)} ids: {sorted(cc.keys())[:5]} ...")

        def set_view(s, cx, cy):
            ej(f"view.s = {s}; view.fitS = {s}; view.cx = {cx}; view.cy = {cy}; view.userMoved = true; scheduleRender();")
            page.wait_for_timeout(400)

        cx = ej("view.cx"); cy = ej("view.cy"); fitS = ej("view.fitS")

        # Level 1: fit view (s = fitS ~ 48 -> fine labels)
        print(f"\n-- Zoom level 1: fit view (s={fitS:.1f}, fine labels) --")
        labels1 = ej("window.__drawnLabels || []")
        print(f"drawn labels ({len(labels1)}): {labels1[:25]}")

        # Level 2: zoom out to s=1.0 -> coarse region labels from region_names.json
        print(f"\n-- Zoom level 2: s=1.0 (coarse region labels) --")
        set_view(1.0, cx, cy)
        labels2 = ej("window.__drawnLabels || []")
        print(f"drawn labels ({len(labels2)}): {labels2[:25]}")

        # Level 3: zoom in to s=60 -> fine labels, plus selected book label
        print(f"\n-- Zoom level 3: s=60 (fine labels, selected book label) --")
        set_view(60.0, cx, cy)
        labels3 = ej("window.__drawnLabels || []")
        print(f"drawn labels ({len(labels3)}): {labels3[:25]}")

        # fallback check: region_names covers every coarse cluster id
        missing = [k for k in cc.keys() if k not in (rn or {}).get("coarse", {})]
        print(f"\ncoarse ids missing from region_names.coarse: {missing}")

        browser.close()

if __name__ == "__main__":
    run_one()
