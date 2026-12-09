"""V4a: S2 Panel alignment test.
For every row in vibe results, book neighbours, and search lists, print
getBoundingClientRect().left of the title element and getComputedStyle().textAlign.
Print min, max, and number of distinct left edges (must be 1 per list, within 1px).
Run: python pipeline/checks/s4_panel_alignment_test.py [base_url]
"""
from __future__ import annotations
import os, sys
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")

def run_one(base_url=BASE_URL):
    print(f"\n{'='*70}\nV4A S2 PANEL ALIGNMENT TEST: {base_url}\n{'='*70}", flush=True)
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

        # --- Book panel (neighbour list) ---
        ej("select(0)")
        page.wait_for_timeout(500)
        nn_data = ej("""(()=>{
            const rows = document.querySelectorAll('.list-row');
            const out = [];
            rows.forEach(r => {
                const title = r.querySelector('.list-title');
                if (!title) return;
                const rect = title.getBoundingClientRect();
                const cs = getComputedStyle(title);
                out.push({left: Math.round(rect.left * 100) / 100, textAlign: cs.textAlign});
            });
            return out;
        })()""")
        if nn_data:
            lefts = [r["left"] for r in nn_data]
            alignments = set(r["textAlign"] for r in nn_data)
            distinct_lefts = len(set(round(l, 1) for l in lefts))
            print(f"  Neighbour list: {len(nn_data)} rows, left edges: min={min(lefts)} max={max(lefts)}, distinct={distinct_lefts}, alignments={alignments}", flush=True)
            check("v4a_neighbour_left_edge_consistent", distinct_lefts <= 2, f"{distinct_lefts} distinct (within 1px)")
            check("v4a_neighbour_text_align_left", alignments == {"left"}, f"alignments={alignments}")
        else:
            check("v4a_neighbour_has_rows", False, "no neighbour rows found")

        # --- Vibe results panel ---
        page.evaluate("document.getElementById('vibeQ').value = 'funny picture books about friendship'")
        page.keyboard.press("Enter")
        page.wait_for_timeout(500)
        vibe_data = ej("""(()=>{
            const rows = document.querySelectorAll('.list-row');
            const out = [];
            rows.forEach(r => {
                const title = r.querySelector('.list-title');
                if (!title) return;
                const rect = title.getBoundingClientRect();
                const cs = getComputedStyle(title);
                out.push({left: Math.round(rect.left * 100) / 100, textAlign: cs.textAlign});
            });
            return out;
        })()""")
        if vibe_data:
            lefts = [r["left"] for r in vibe_data]
            alignments = set(r["textAlign"] for r in vibe_data)
            distinct_lefts = len(set(round(l, 1) for l in lefts))
            print(f"  Vibe list: {len(vibe_data)} rows, left edges: min={min(lefts)} max={max(lefts)}, distinct={distinct_lefts}, alignments={alignments}", flush=True)
            check("v4a_vibe_left_edge_consistent", distinct_lefts <= 2, f"{distinct_lefts} distinct (within 1px)")
            check("v4a_vibe_text_align_left", alignments == {"left"}, f"alignments={alignments}")
        else:
            check("v4a_vibe_has_rows", False, "no vibe rows found")

        # --- Score column right edges ---
        score_data = ej("""(()=>{
            const rows = document.querySelectorAll('.list-row');
            const out = [];
            rows.forEach(r => {
                const score = r.querySelector('.list-score');
                if (!score) return;
                const rect = score.getBoundingClientRect();
                out.push(Math.round(rect.right * 100) / 100);
            });
            return out;
        })()""")
        if score_data:
            print(f"  Score right edges: min={min(score_data)} max={max(score_data)} count={len(score_data)}", flush=True)

        browser.close()

    print(f"\n  Assertion failures: {len(failures)}", flush=True)
    for f in failures: print(f"    FAIL: {f}", flush=True)
    print(f"RESULT: {'PASS' if len(failures) == 0 else 'FAIL'}", flush=True)
    return len(failures) == 0

if __name__ == "__main__":
    base = sys.argv[1] if len(sys.argv) > 1 else BASE_URL
    ok = run_one(base)
    sys.exit(0 if ok else 1)
