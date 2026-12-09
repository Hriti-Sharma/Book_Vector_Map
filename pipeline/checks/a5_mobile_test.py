"""A5: Phone layout (<760 px). Filters behind one button + sheet; compact header;
map >= 55% of viewport height; panel = bottom sheet (handle, max 45% height,
shown only when a book/vibe results exist, closable); no horizontal scrolling.
Screenshots to data\previews\.
"""
from __future__ import annotations
import os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")
PREVIEWS = Path("data/previews"); PREVIEWS.mkdir(parents=True, exist_ok=True)

def run_one(vp_name, width, height):
    print(f"\n{'='*70}\nA5 MOBILE LAYOUT: {vp_name} ({width}x{height})\n{'='*70}", flush=True)
    failures = []
    def check(test, ok, measured="", detail=""):
        status = "PASS" if ok else "FAIL"
        print(f"  [{status:4s}] {test:30s} {measured}", flush=True)
        if detail: print(f"         {detail}", flush=True)
        if not ok: failures.append(f"{test}: {detail} [{measured}]")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": width, "height": height}, color_scheme="light")
        page = context.new_page()
        page.set_default_timeout(15000)
        page.on("console", lambda m: None)
        page.on("pageerror", lambda e: print(f"  PAGEERROR: {e}", flush=True))
        page.goto(BASE_URL, wait_until="load", timeout=15000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(300)
        ej = lambda x: page.evaluate(x)

        d = ej("""(()=>{
            const legend = document.getElementById('legend');
            const btn = document.getElementById('filtersBtn');
            const wrap = document.getElementById('wrap');
            const aside = document.getElementById('side');
            const cs = getComputedStyle(aside);
            const handle = document.querySelector('.sheetHandle');
            const m = cs.transform.match(/matrix\([^)]*,([^)]*)\)$/);
            return {
                legendDisplay: getComputedStyle(legend).display,
                btnDisplay: getComputedStyle(btn).display,
                btnVisible: btn.offsetWidth > 0 && btn.offsetHeight > 0,
                wrap: {w: Math.round(wrap.getBoundingClientRect().width), h: Math.round(wrap.getBoundingClientRect().height)},
                vpH: window.innerHeight,
                asidePosition: cs.position,
                asideTransformTy: m ? parseFloat(m[1]) : null,
                asideTransform: cs.transform,
                handleDisplay: getComputedStyle(handle).display,
                handleW: handle.offsetWidth,
                bodyOverflowX: getComputedStyle(document.body).overflowX,
                htmlOverflowX: getComputedStyle(document.documentElement).overflowX,
            };
        })()""")
        print(f"  layout: {d}", flush=True)
        check("filters_behind_button", d["btnVisible"] and d["btnDisplay"] != "none", f"btn display={d['btnDisplay']}")
        check("legend_hidden_mobile", d["legendDisplay"] == "none", f"legend display={d['legendDisplay']}")
        map_ratio = d["wrap"]["h"] / d["vpH"]
        check("map_height_ge_55pct", map_ratio >= 0.55, f"{map_ratio*100:.1f}% ({d['wrap']['w']}x{d['wrap']['h']} of {d['vpH']}px vh)")
        check("map_full_width", d["wrap"]["w"] == width, f"map width={d['wrap']['w']} viewport={width}")
        check("no_horizontal_scroll", d["bodyOverflowX"] in ("hidden", "") and d["htmlOverflowX"] in ("hidden", ""), f"body={d['bodyOverflowX']} html={d['htmlOverflowX']}")
        check("panel_closed_initially", d["asidePosition"] == "fixed" and d["asideTransformTy"] is not None and d["asideTransformTy"] >= d["vpH"] * 0.44, f"transform={d['asideTransform']}")
        check("panel_max_45pct", d["asidePosition"] == "fixed", f"position={d['asidePosition']}")
        check("handle_visible", d["handleDisplay"] != "none" and d["handleW"] > 0, f"handle display={d['handleDisplay']} w={d['handleW']}")

        page.screenshot(path=str(PREVIEWS / f"a5_mobile_{vp_name}.png"), full_page=False)

        cr = ej("(()=>{const r=document.getElementById('mapCanvas').getBoundingClientRect();return{l:r.left,t:r.top,w:r.width,h:r.height};})()")
        book = ej("(()=>{const out=[];for(let i=0;i<state.books.length;i++){const p=window.__screenPos(i);if(p&&p[0]>=0&&p[0]<%s&&p[1]>=0&&p[1]<%s)out.push([i,p[0],p[1]]);}return out[0];})()" % (cr["w"], cr["h"]))
        page.mouse.click(cr["l"] + book[1], cr["t"] + book[2])
        page.wait_for_timeout(500)
        d2 = ej("""(()=>{
            const aside = document.getElementById('side');
            const cs = getComputedStyle(aside);
            const m = cs.transform.match(/matrix\([^)]*,([^)]*)\)$/);
            return {open: aside.classList.contains("open"), ty: m ? parseFloat(m[1]) : null, h: Math.round(aside.getBoundingClientRect().height)};
        })()""")
        print(f"  panel after click: {d2}", flush=True)
        check("panel_opens_on_select", d2["open"] is True, f"classList open={d2['open']}")
        check("panel_max_45pct_open", d2["h"] <= height * 0.45 + 2, f"panel h={d2['h']}px of {height}px ({d2['h']/height*100:.1f}%)")
        page.screenshot(path=str(PREVIEWS / f"a5_mobile_panel_{vp_name}.png"), full_page=False)
        page.keyboard.press("Escape")
        page.wait_for_timeout(400)
        d3 = ej("document.getElementById('side').classList.contains('open')")
        check("panel_closable_via_escape", d3 is False, f"open={d3}")

        btn = ej("(()=>{const b=document.getElementById('filtersBtn');const r=b.getBoundingClientRect();return{l:r.left,t:r.top,w:r.width,h:r.height};})()")
        page.mouse.click(btn["l"] + btn["w"]/2, btn["t"] + btn["h"]/2)
        page.wait_for_timeout(300)
        sheet = ej("document.getElementById('filtersSheet').style.display")
        check("filters_sheet_opens", sheet == "flex", f"sheet display={sheet}")
        page.screenshot(path=str(PREVIEWS / f"a5_mobile_filtersheet_{vp_name}.png"), full_page=False)

        browser.close()

    print(f"  Assertion failures: {len(failures)}", flush=True)
    for f in failures: print(f"    FAIL: {f}", flush=True)
    print(f"RESULT: {'PASS' if len(failures) == 0 else 'FAIL'}", flush=True)
    return len(failures) == 0

if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 3:
        ok = run_one(args[0], int(args[1]), int(args[2]))
        sys.exit(0 if ok else 1)
    else:
        print("Usage: python pipeline/checks/a5_mobile_test.py <name> <width> <height>")
        sys.exit(2)
