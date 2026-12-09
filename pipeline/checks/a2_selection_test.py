"""A2: Default selection - nothing selected at load (state.sel=-1); cluster labels only.
Click sets selection; hiding the selected book's genre clears it; Escape and
empty-map clicks clear it; hash deep links still restore selection.
"""
from __future__ import annotations
import os, sys
from urllib.parse import quote
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")
SCHEMES = ("light", "dark")
VIEWPORTS = {"1600x900": {"width": 1600, "height": 900}, "390x844": {"width": 390, "height": 844}}

def run_one(scheme, vp_name):
    vp = VIEWPORTS[vp_name]
    print(f"\n{'='*70}\nA2 SELECTION TEST: scheme={scheme} viewport={vp_name}\n{'='*70}", flush=True)
    failures = []
    def check(test, ok, measured="", detail=""):
        status = "PASS" if ok else "FAIL"
        print(f"  [{status:4s}] {test:30s} {measured}", flush=True)
        if detail: print(f"         {detail}", flush=True)
        if not ok: failures.append(f"{test}: {detail} [{measured}]")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport=vp, color_scheme=scheme)
        page = context.new_page()
        page.set_default_timeout(15000)
        page.on("console", lambda m: None)
        page.on("pageerror", lambda e: print(f"  PAGEERROR: {e}", flush=True))
        page.goto(BASE_URL, wait_until="load", timeout=15000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(300)

        def ej(x): return page.evaluate(x)

        sel0 = ej("state.sel")
        check("load_sel_is_minus_one", sel0 == -1, f"sel={sel0}")

        cr = ej("(()=>{const r=document.getElementById('mapCanvas').getBoundingClientRect();return{l:r.left,t:r.top,w:r.width,h:r.height};})()")
        book = ej("(()=>{const out=[];for(let i=0;i<state.books.length;i++){const p=window.__screenPos(i);if(p&&p[0]>=0&&p[0]<%s&&p[1]>=0&&p[1]<%s)out.push([i,p[0],p[1]]);}return out[0];})()" % (cr["w"], cr["h"]))
        i, bx, by = book
        genre = ej(f"state.books[{i}].genre")
        genre_name = ej(f"genreName({genre})")
        wk = ej(f"state.books[{i}].work_key")
        title = ej(f"state.books[{i}].title")
        print(f"  book {i}: {title!r} genre={genre_name} wk={wk}", flush=True)
        # click the book
        page.mouse.click(cr["l"] + bx, cr["t"] + by)
        page.wait_for_timeout(400)
        sel1 = ej("state.sel")
        check("click_sets_sel", sel1 == i, f"sel={sel1}")
        h2 = ej("document.getElementById('sideContent').querySelector('h2')?.innerText || ''")
        check("panel_shows_title", h2 == title, f"h2={h2!r}")

        # pick a different genre chip and click it -> include-only that genre
        names = ej("state.meta.genre_names")
        others = [g for g in names if g != genre_name]
        target = others[0]
        print(f"  selecting genre chip {target!r} (to hide {genre_name})", flush=True)
        def find_chip(container):
            return ej("""(()=>{
                const target = %r;
                const container = document.getElementById(%r);
                if (!container) return null;
                for (const c of container.querySelectorAll('.chip')) {
                    if (c.textContent.trim() === target) {
                        const r = c.getBoundingClientRect();
                        return {name: c.textContent.trim(), pressed: c.getAttribute('aria-pressed'), l: r.left, t: r.top, w: r.width, h: r.height};
                    }
                }
                return null;
            })()""" % (target, container))
        chip = find_chip("legend")
        if not chip or chip["w"] <= 0 or chip["w"] != chip["w"]:
            # mobile: legend is hidden behind the Filters button -> open the sheet first
            btn = ej("(()=>{const b=document.getElementById('filtersBtn');const r=b.getBoundingClientRect();return{l:r.left,t:r.top,w:r.width,h:r.height};})()")
            page.mouse.click(btn["l"] + btn["w"]/2, btn["t"] + btn["h"]/2)
            page.wait_for_timeout(300)
            chip = find_chip("sheetChips")
        check("genre_chip_found", chip is not None and chip["w"] > 0, target)
        if chip:
            print(f"  chip {target!r} pressed={chip['pressed']}", flush=True)
            page.mouse.click(chip["l"] + chip["w"]/2, chip["t"] + chip["h"]/2)
            page.wait_for_timeout(400)
            sel2 = ej("state.sel")
            check("filter_hides_selected_clears_sel", sel2 == -1, f"sel={sel2}")
            h2b = ej("document.getElementById('sideContent').querySelector('h2')?.innerText || ''")
            check("panel_back_to_empty", "Explore the map" in (h2b or ""), f"h2={h2b!r}")
            visible_count = ej("window.__visibleCount()")
            total = ej("state.meta.num_books")
            target_count = ej("(()=>{let n=0;for(let i=0;i<state.books.length;i++){if(genreName(state.books[i].genre)===%r)n++;}return n;})()" % target)
            check("visible_count_equals_chosen_genre", visible_count == target_count, f"{visible_count} of {total} (expected {target_count})")

            # click same chip again -> deselect -> all shown
            page.mouse.click(chip["l"] + chip["w"]/2, chip["t"] + chip["h"]/2)
            page.wait_for_timeout(400)
            visible_count = ej("window.__visibleCount()")
            total = ej("state.meta.num_books")
            check("deselect_shows_all", visible_count == total, f"{visible_count} of {total}")
            # close the filters sheet again if it is open (mobile)
            sheet_open = ej("document.getElementById('filtersSheet')?.style.display === 'flex'")
            if sheet_open:
                btn = ej("(()=>{const b=document.getElementById('filtersBtn');const r=b.getBoundingClientRect();return{l:r.left,t:r.top,w:r.width,h:r.height};})()")
                page.mouse.click(btn["l"] + btn["w"]/2, btn["t"] + btn["h"]/2)
                page.wait_for_timeout(300)

        # Escape clears selection (recompute book position: flyTo recentred the map)
        pos = ej(f"window.__screenPos({i})")
        page.mouse.click(cr["l"] + pos[0], cr["t"] + pos[1])
        page.wait_for_timeout(400)
        check("sel_set_again", ej("state.sel") == i, f"sel={ej('state.sel')}")
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)
        check("escape_clears_sel", ej("state.sel") == -1, f"sel={ej('state.sel')}")

        # click empty map space clears selection (book click then off-canvas click)
        pos = ej(f"window.__screenPos({i})")
        page.mouse.click(cr["l"] + pos[0], cr["t"] + pos[1])
        page.wait_for_timeout(400)
        check("sel_set_again2", ej("state.sel") == i, f"sel={ej('state.sel')}")
        page.mouse.click(cr["l"] + 40, cr["t"] + 40)
        page.wait_for_timeout(300)
        page.mouse.click(cr["l"] + 40, cr["t"] + 40)
        page.wait_for_timeout(300)
        check("empty_click_clears_sel", ej("state.sel") == -1, f"sel={ej('state.sel')}")

        # hash deep link restores selection (full page load with hash)
        hash_page = context.new_page()
        hash_page.set_default_timeout(15000)
        hash_page.goto(BASE_URL + "#wk=" + quote(wk) + "&z=2&tx=0&ty=0", wait_until="load", timeout=15000)
        hash_page.wait_for_function("window.__mapReady === true", timeout=60000)
        hash_page.wait_for_timeout(400)
        hej = lambda x: hash_page.evaluate(x)
        restored = hej("state.sel")
        check("hash_restores_selection", restored == i, f"sel={restored}")
        h2c = hej("document.getElementById('sideContent').querySelector('h2')?.innerText || ''")
        check("hash_panel_shows_title", h2c == title, f"h2={h2c!r}")
        hash_page.close()

        browser.close()

    print(f"  Assertion failures: {len(failures)}", flush=True)
    for f in failures: print(f"    FAIL: {f}", flush=True)
    print(f"RESULT: {'PASS' if len(failures) == 0 else 'FAIL'}", flush=True)
    return len(failures) == 0

if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 2:
        ok = run_one(args[0], args[1])
        sys.exit(0 if ok else 1)
    else:
        print("Usage: python pipeline/checks/a2_selection_test.py <scheme> <viewport>")
        sys.exit(2)
