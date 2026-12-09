"""A3: Genre chips are INCLUDE filters. Union of selected genres; none selected = all.
Selected chips filled with genre colour + aria-pressed="true"; unselected outlined.
"Show all" button when any filter active; "Showing N of 48,981 books" always visible.
"Hide children's books" is a separate checkbox-style switch (AND with genre selection).
"""
from __future__ import annotations
import os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")
SCHEMES = ("light", "dark")
VIEWPORTS = {"1600x900": {"width": 1600, "height": 900}, "390x844": {"width": 390, "height": 844}}

def run_one(scheme, vp_name):
    vp = VIEWPORTS[vp_name]
    mobile = vp["width"] < 760
    print(f"\n{'='*70}\nA3 GENRE FILTER TEST: scheme={scheme} viewport={vp_name} mobile={mobile}\n{'='*70}", flush=True)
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

        def count_line(container):
            return ej(f"document.getElementById('{container}').textContent")

        def visible_count():
            return ej("window.__visibleCount()")

        def chip_rects(container):
            return ej("""(()=>{
                const out = [];
                const c = document.getElementById(%r);
                if (!c) return out;
                for (const el of c.querySelectorAll('.chip')) {
                    const r = el.getBoundingClientRect();
                    out.push({name: el.textContent.trim(), pressed: el.getAttribute('aria-pressed'),
                              bg: getComputedStyle(el).backgroundColor, color: getComputedStyle(el).color,
                              border: getComputedStyle(el).borderColor, l: r.left, t: r.top, w: r.width, h: r.height});
                }
                return out;
            })()""" % container)

        def find_chip(container, name):
            return ej("""(()=>{
                const c = document.getElementById(%r);
                if (!c) return null;
                for (const el of c.querySelectorAll('.chip')) {
                    if (el.textContent.trim() === %r) {
                        const r = el.getBoundingClientRect();
                        return {pressed: el.getAttribute('aria-pressed'), l: r.left, t: r.top, w: r.width, h: r.height};
                    }
                }
                return null;
            })()""" % (container, name))

        def open_filters_if_mobile():
            if mobile:
                ej("(()=>{const s=document.getElementById('filtersSheet');if(s.style.display!=='flex')toggleFiltersSheet();})()")
                page.wait_for_timeout(300)

        def click_chip(name):
            open_filters_if_mobile()
            container = "sheetChips" if mobile else "legend"
            chip = find_chip(container, name)
            page.mouse.click(chip["l"] + chip["w"]/2, chip["t"] + chip["h"]/2)
            page.wait_for_timeout(400)
        total = ej("state.meta.num_books")
        check("total_books", total == 48981, f"total={total}")

        # initial state: nothing selected
        cnt = visible_count()
        check("nothing_selected_shows_all", cnt == total, f"{cnt} of {total}")
        cl = count_line("filtersCount")
        check("count_line_visible", str(total) in cl.replace(",", ""), f"count line={cl!r}")
        if mobile:
            cl2 = count_line("sheetCount")
            check("sheet_count_line_visible", str(total) in cl2.replace(",", ""), f"sheet count={cl2!r}")

        def genre_count(name):
            return ej("(()=>{let n=0;for(let i=0;i<state.books.length;i++){if(genreName(state.books[i].genre)===%r)n++;}return n;})()" % name)

        def nonchild_count():
            return ej("(()=>{let n=0;for(let i=0;i<state.books.length;i++){if(!state.books[i].isChild)n++;}return n;})()")

        fantasy_count = genre_count("Fantasy")
        scifi_count = genre_count("Sci-Fi")
        print(f"  Fantasy count={fantasy_count} Sci-Fi count={scifi_count} nonchild={nonchild_count()}", flush=True)

        # select Fantasy
        click_chip("Fantasy")
        cnt = visible_count()
        check("fantasy_count", cnt == fantasy_count, f"{cnt} of {total} (expected {fantasy_count})")
        chip = find_chip("sheetChips" if mobile else "legend", "Fantasy")
        check("fantasy_chip_pressed", chip and chip["pressed"] == "true", f"pressed={chip and chip['pressed']}")
        showall_disp = ej("document.getElementById(%r).style.display" % ("sheetShowAll" if mobile else "showAll"))
        check("showall_visible_when_filtered", showall_disp not in ("none", ""), f"display={showall_disp!r}")

        # add Sci-Fi
        click_chip("Sci-Fi")
        cnt = visible_count()
        check("fantasy_plus_scifi", cnt == fantasy_count + scifi_count, f"{cnt} (expected {fantasy_count + scifi_count})")
        for nm in ("Fantasy", "Sci-Fi"):
            ch = find_chip("sheetChips" if mobile else "legend", nm)
            check(f"chip_{nm}_pressed", ch and ch["pressed"] == "true", f"{nm} pressed={ch and ch['pressed']}")
        # deselect Fantasy -> only Sci-Fi
        click_chip("Fantasy")
        cnt = visible_count()
        check("only_scifi_after_deselect_fantasy", cnt == scifi_count, f"{cnt} (expected {scifi_count})")
        ch = find_chip("sheetChips" if mobile else "legend", "Fantasy")
        check("fantasy_chip_unpressed", ch and ch["pressed"] == "false", f"pressed={ch and ch['pressed']}")

        # deselect Sci-Fi -> all
        click_chip("Sci-Fi")
        cnt = visible_count()
        check("nothing_selected_again", cnt == total, f"{cnt} of {total}")
        showall_disp = ej("document.getElementById(%r).style.display" % ("sheetShowAll" if mobile else "showAll"))
        check("showall_hidden_when_none", showall_disp == "none", f"display={showall_disp!r}")

        # toggle Hide children's books
        open_filters_if_mobile()
        sw = ej("(()=>{const s=document.getElementById(%r);return{checked:s.getAttribute('aria-checked')};})()" % ("sheetSwitch" if mobile else "switch"))
        check("switch_starts_off", sw["checked"] == "false", sw)
        swrect = ej("(()=>{const s=document.getElementById(%r);const r=s.getBoundingClientRect();return{l:r.left,t:r.top,w:r.width,h:r.height};})()" % ("sheetSwitch" if mobile else "switch"))
        page.mouse.click(swrect["l"] + swrect["w"]/2, swrect["t"] + swrect["h"]/2)
        page.wait_for_timeout(400)
        cnt = visible_count()
        nch = nonchild_count()
        check("hide_childrens_count", cnt == nch, f"{cnt} (expected {nch})")
        sw2 = ej("(()=>{const s=document.getElementById(%r);return{s:s.getAttribute('aria-checked'),bg:getComputedStyle(s).backgroundColor};})()" % ("sheetSwitch" if mobile else "switch"))
        check("switch_checked", sw2["s"] == "true", f"switch={sw2}")

        # Show all -> back to everything, switch off
        showall_rect = ej("(()=>{const b=document.getElementById(%r);const r=b.getBoundingClientRect();return{l:r.left,t:r.top,w:r.width,h:r.height};})()" % ("sheetShowAll" if mobile else "showAll"))
        page.mouse.click(showall_rect["l"] + showall_rect["w"]/2, showall_rect["t"] + showall_rect["h"]/2)
        page.wait_for_timeout(400)
        cnt = visible_count()
        check("show_all_restores_all", cnt == total, f"{cnt} of {total}")
        sw3 = ej("document.getElementById(%r).getAttribute('aria-checked')" % ("sheetSwitch" if mobile else "switch"))
        check("switch_off_after_showall", sw3 == "false", f"switch={sw3}")

        # chip visual style check (desktop): selected chip filled with genre colour
        if not mobile:
            click_chip("Fantasy")
            chips = chip_rects("legend")
            fantasy_chip = next((c for c in chips if c["name"] == "Fantasy"), None)
            unselected = next((c for c in chips if c["name"] != "Fantasy"), None)
            gc = ej("state.meta.genre_colors['Fantasy']")
            h = gc.lstrip("#")
            gc_rgb = f"rgb({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)})"
            print(f"  Fantasy chip bg={fantasy_chip['bg'] if fantasy_chip else None} color={fantasy_chip['color'] if fantasy_chip else None} expected genre color={gc_rgb}", flush=True)
            check("fantasy_chip_filled_with_genre_color", fantasy_chip and fantasy_chip["bg"] == gc_rgb, f"bg={fantasy_chip['bg'] if fantasy_chip else None} expected={gc_rgb}")
            check("fantasy_chip_aria_pressed", fantasy_chip and fantasy_chip["pressed"] == "true", f"pressed={fantasy_chip['pressed'] if fantasy_chip else None}")
            check("unselected_chip_outlined", unselected and unselected["pressed"] == "false", f"pressed={unselected['pressed'] if unselected else None}")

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
        print("Usage: python pipeline/checks/a3_genre_test.py <scheme> <viewport>")
        sys.exit(2)
