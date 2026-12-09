"""Page interaction test for the Book Vector Map."""
from __future__ import annotations
import os, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")
T = 15000
SCHEMES = ("light", "dark")
VIEWPORTS = {"1600x900": {"w": 1600, "h": 900}, "1280x720": {"w": 1280, "h": 720}, "390x844": {"w": 390, "h": 844}}
PREVIEWS = Path("data/previews")
PREVIEWS.mkdir(parents=True, exist_ok=True)

def run_one(scheme, vp_name):
    vp = VIEWPORTS[vp_name]
    print(f"\n{'='*70}\nPAGE INTERACTION TEST: scheme={scheme} vp={vp_name}\n{'='*70}", flush=True)
    failures = []
    errors = []

    def check(test, ok, measured="", detail=""):
        status = "PASS" if ok else "FAIL"
        print(f"  [{status:4s}] {test:30s} {measured}", flush=True)
        if detail:
            print(f"         {detail}", flush=True)
        if not ok:
            failures.append(f"{test}: {detail} [{measured}]")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": vp["w"], "height": vp["h"]}, color_scheme=scheme)
        page = ctx.new_page()
        page.set_default_timeout(T)
        page.on("console", lambda m: None if "covers.openlibrary.org" in m.text or m.type != "error" else errors.append(f"CONSOLE [{m.type}] {m.text}"))
        page.on("pageerror", lambda e: errors.append(f"PAGEERROR: {e}"))
        page.on("requestfailed", lambda r: None if "covers.openlibrary.org" in r.url else errors.append(f"REQFAIL {r.url} {r.failure}"))

        page.goto(BASE_URL, wait_until="load", timeout=T)
        page.wait_for_function("window.__mapReady === true", timeout=T)
        page.wait_for_timeout(1000)

        def ej(x):
            return page.evaluate(x)

        def stext():
            return ej("document.getElementById('sideContent').innerText || ''")

        def sheightml():
            return ej("document.getElementById('sideContent').innerHTML || ''")

        # Search "Hunger" with REAL INPUT
        page.locator("#q").click()
        page.keyboard.type("Hunger", delay=0)
        page.wait_for_timeout(500)
        st = stext()
        check("search Hunger sets term", ej("state.term") == "hunger", f"term={ej('state.term')!r}")
        check("search Hunger filters map", ej("window.__visibleCount()") == ej("(()=>{const t='hunger'.toLowerCase();let n=0;for(let i=0;i<state.books.length;i++){const b=state.books[i];const s=(b.title+' '+b.author+' '+(b.subjects||[]).join(' ')+' '+b.genre).toLowerCase();if(s.includes(t))n++;}return n;})()"), f"visible={ej('window.__visibleCount()')}")

        # Search "Atomic"
        page.keyboard.press("Control+a")
        page.keyboard.type("Atomic", delay=0)
        page.wait_for_timeout(500)
        st = stext()
        check("search Atomic filters map", ej("window.__visibleCount()") == ej("(()=>{const t='atomic'.toLowerCase();let n=0;for(let i=0;i<state.books.length;i++){const b=state.books[i];const s=(b.title+' '+b.author+' '+(b.subjects||[]).join(' ')+' '+b.genre).toLowerCase();if(s.includes(t))n++;}return n;})()"), f"visible={ej('window.__visibleCount()')}")

        # Search "Dune"
        page.keyboard.press("Control+a")
        page.keyboard.type("Dune", delay=0)
        page.wait_for_timeout(500)
        st = stext()
        check("search Dune filters map", ej("window.__visibleCount()") == ej("(()=>{const t='dune'.toLowerCase();let n=0;for(let i=0;i<state.books.length;i++){const b=state.books[i];const s=(b.title+' '+b.author+' '+(b.subjects||[]).join(' ')+' '+b.genre).toLowerCase();if(s.includes(t))n++;}return n;})()"), f"visible={ej('window.__visibleCount()')}")

        # Search nonsense
        page.keyboard.press("Control+a")
        page.keyboard.type("xyzzyplughqwerty", delay=0)
        page.wait_for_timeout(500)
        st = stext()
        sh = ej("document.getElementById('sideContent').innerHTML || ''")
        check("nonsense shows 'not on this map'", "not on this map" in st.lower(), st[:200])
        check("nonsense has openlibrary link", "openlibrary.org" in sh, "no openlibrary link")

        # Clear search
        page.keyboard.press("Control+a")
        page.keyboard.type("", delay=0)
        page.wait_for_timeout(300)

        # --- select + fly: Hunger / Atomic / Dune ---
        def find_book(substr):
            return ej(f"(()=>{{for(let i=0;i<state.books.length;i++){{const b=state.books[i];if((b.title+' '+b.author).toLowerCase().includes({substr!r}.toLowerCase()))return i;}}return -1;}})()")

        for title in ["Hunger", "Atomic", "Dune"]:
            idx = find_book(title)
            if idx >= 0:
                ej(f"select({idx})")
                page.wait_for_timeout(500)
                check(f"select {title} sets sel", ej("state.sel") == idx, f"sel={ej('state.sel')}")
                b = ej(f"state.books[{idx}]")
                cx = ej("view.cx"); cy = ej("view.cy")
                check(f"flyTo {title} centers book", abs(cx - b["x"]) < 1.5 and abs(cy - b["y"]) < 1.5, f"view=({cx:.1f},{cy:.1f}) book=({b['x']:.1f},{b['y']:.1f})")
            else:
                check(f"select {title} found", False, "book not found")

        # --- About open/close (button + Escape) ---
        page.locator("#aboutBtn").click()
        page.wait_for_timeout(300)
        about_disp = ej("document.getElementById('about').style.display")
        check("About opens", about_disp != "none", f"display={about_disp!r}")
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)
        about_disp = ej("document.getElementById('about').style.display")
        check("About closes on Escape", about_disp == "none", f"display={about_disp!r}")
        # --- neighbour click ---
        ej("select(0)")
        page.wait_for_timeout(500)
        nn_count = ej("document.querySelectorAll('.list-row').length")
        if nn_count > 0:
            page.locator(".list-row").first.click()
            page.wait_for_timeout(500)
            check("neighbour click selects book", ej("state.sel") >= 0 and ej("state.sel") != 0, f"sel={ej('state.sel')}")
        check("has neighbours", nn_count > 0, f"{nn_count} neighbours")

        # --- hash deep link ---
        wk = ej("state.books[0].work_key")
        if wk:
            ej(f"location.hash = 'wk=' + encodeURIComponent({wk!r}) + '&z=2&tx=0&ty=0'")
            ej("hashToState()")
            page.wait_for_timeout(500)
            row0 = ej("state.shards['" + str(wk) + "'].row")
            check("hash deep link selects book", ej("state.sel") == row0, f"sel={ej('state.sel')} row={row0}")

        # --- focus order + visible focus ring ---
        ej("document.getElementById('q').focus()")
        page.wait_for_timeout(200)
        check("search receives focus", ej("document.activeElement.id") == "q", f"active={ej('document.activeElement.id')!r}")
        page.keyboard.press("Tab")
        page.wait_for_timeout(200)
        active_after_tab = ej("document.activeElement.id || document.activeElement.className || ''")
        check("focus moves on Tab", active_after_tab != "q", f"active={active_after_tab!r}")
        ring = ej("(()=>{const el=document.activeElement;const s=window.getComputedStyle(el);return !!(s.outline && s.outline!=='none' && s.outline!=='0px none rgb(0, 0, 0)');})()")
        ow = ej("window.getComputedStyle(document.activeElement).outlineWidth")
        oc = ej("window.getComputedStyle(document.activeElement).outlineColor")
        check("focus ring visible", bool(ring) or (ow and ow not in (None, "0px", "medium")), f"outlineWidth={ow!r} outlineColor={oc!r}")

        # --- 390x844 bottom sheet / no h-scroll (mobile vp only) ---
        if vp_name == "390x844":
            ej("document.getElementById('filtersBtn')?.click()")
            page.wait_for_timeout(300)
            sheet_open = ej("document.getElementById('filtersSheet')?.classList.contains('open') || document.getElementById('side')?.classList.contains('open')")
            sw = ej("document.documentElement.scrollWidth"); cw = ej("document.documentElement.clientWidth")
            check("mobile bottom sheet opens", sheet_open, f"sheet_open={sheet_open}")
            check("no horizontal scroll", sw <= cw, f"scrollWidth={sw} clientWidth={cw}")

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
        ok_all = True
        for scheme in SCHEMES:
            for vp_name in VIEWPORTS:
                ok_all &= run_one(scheme, vp_name)
        sys.exit(0 if ok_all else 1)
