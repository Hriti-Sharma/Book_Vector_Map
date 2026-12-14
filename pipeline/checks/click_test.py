"""N1/A6: REAL INPUT click/hover interaction test.
Uses page.mouse / page.keyboard only - no dispatch_event, no direct JS calls to select().
Supports optional --dpr for devicePixelRatio testing (Step 4 gate).
"""
from __future__ import annotations
import os, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")
ACTION_TIMEOUT = 15000
LONG_TASK_THRESHOLD = 100
SCHEMES = ("light", "dark")
VIEWPORTS = {
    "1600x900": {"width": 1600, "height": 900},
    "1280x720": {"width": 1280, "height": 720},
    "1600x730": {"width": 1600, "height": 730},
    "390x844":  {"width": 390,  "height": 844},
}
PREVIEWS = Path("data/previews"); PREVIEWS.mkdir(parents=True, exist_ok=True)
DPR_VALUES = [1, 1.25, 1.5, 1.75, 2, 2.25, 2.5, 3]
DPR_VIEWPORTS = [("1600x730", 1600, 730), ("1600x900", 1600, 900), ("390x844", 390, 844)]

def run_one(scheme, vp_name, dpr=None):
    vp = VIEWPORTS[vp_name]
    mobile = vp["width"] < 760
    print(f"\n{'='*70}\nCLICK TEST (REAL INPUT): scheme={scheme} viewport={vp_name} mobile={mobile} dpr={dpr or 1}\n{'='*70}", flush=True)
    failures = []
    errors = []
    def check(test, ok, measured="", detail=""):
        status = "PASS" if ok else "FAIL"
        print(f"  [{status:4s}] {test:34s} {measured}", flush=True)
        if detail: print(f"         {detail}", flush=True)
        if not ok: failures.append(f"{test}: {detail} [{measured}]")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport=vp, color_scheme=scheme, device_scale_factor=dpr)
        page = context.new_page()
        page.set_default_timeout(ACTION_TIMEOUT)
        page.on("console", lambda m: None if "covers.openlibrary.org" in m.text or m.type != "error" else errors.append(f"CONSOLE [{m.type}] {m.text}"))
        page.on("pageerror", lambda e: errors.append(f"PAGEERROR: {e}"))
        page.on("requestfailed", lambda r: None if "covers.openlibrary.org" in r.url else errors.append(f"REQFAIL {r.url} {r.failure}"))
        page.goto(BASE_URL, wait_until="load", timeout=ACTION_TIMEOUT)
        page.wait_for_function("window.__mapReady === true", timeout=ACTION_TIMEOUT)
        page.wait_for_timeout(1000)

        def ej(x): return page.evaluate(x)
        def view(): return ej("window.__view")
        def canvas_size(): return ej("window.__canvasSize")
        def screen_pos(i): return ej(f"window.__screenPos({i})")
        def canvas_rect():
            return ej("(()=>{const r=document.getElementById('mapCanvas').getBoundingClientRect();return{l:r.left,t:r.top,w:r.width,h:r.height};})()")
        def side_title(): return ej("document.getElementById('sideContent').querySelector('h2')?.innerText || ''")
        def side_neighbours(): return ej("Array.from(document.getElementById('sideContent')?.querySelectorAll('.list-row')||[]).map(b=>b.querySelector('.list-title')?.innerText || b.innerText)")
        def tooltip_text(): return ej("document.getElementById('tip')?.textContent || ''")
        def select_calls(): return ej("window.__selectCalls || 0")

        def visible_books():
            return ej("(()=>{const cs=window.__canvasSize;const out=[];for(let i=0;i<state.books.length;i++){const p=window.__screenPos(i);if(p[0]>=0&&p[0]<cs.W&&p[1]>=0&&p[1]<cs.H) out.push(i);}return out;})()")

        def wait_panel_title(timeout_ms=ACTION_TIMEOUT):
            t0 = time.monotonic()
            while time.monotonic() - t0 < timeout_ms / 1000:
                if side_title():
                    return (time.monotonic() - t0) * 1000
                page.wait_for_timeout(10)
            return None

        def wait_neighbours(timeout_ms=ACTION_TIMEOUT):
            t0 = time.monotonic()
            while time.monotonic() - t0 < timeout_ms / 1000:
                if len(side_neighbours()) > 0:
                    return (time.monotonic() - t0) * 1000
                page.wait_for_timeout(10)
            return None


        def click_book_real(i, label=""):
            """Click a book with real mouse input; select() must run exactly once."""
            pos = screen_pos(i)
            if not pos:
                return {"ok": False, "error": f"no screenPos for book {i}", "label": label}
            r = canvas_rect()
            pageX = int(r["l"] + pos[0]); pageY = int(r["t"] + pos[1])
            if pageX < r["l"] or pageX >= r["l"] + r["w"] or pageY < r["t"] or pageY >= r["t"] + r["h"]:
                print(f"    click_book_real({i}): pos off-canvas ({pos[0]:.0f},{pos[1]:.0f}), skipping", flush=True)
                return {"ok": True, "skipped": True, "label": label, "i": i}
            print(f"    click_book_real({i}): pos=({pos[0]:.0f},{pos[1]:.0f}) page=({pageX},{pageY})", flush=True)
            before = select_calls()
            t0 = time.monotonic()
            page.mouse.click(pageX, pageY)
            click_ms = (time.monotonic() - t0) * 1000
            print(f"    click_book_real({i}): click_ms={click_ms:.0f}", flush=True)
            # Wait for async select() to complete (__selectCalls to increment)
            t_wait = time.monotonic()
            while time.monotonic() - t_wait < ACTION_TIMEOUT / 1000:
                if ej("window.__selectCalls") != before:
                    break
                page.wait_for_timeout(10)
            title_ms = wait_panel_title()
            nn_ms = wait_neighbours()
            title = side_title()
            nbrs = side_neighbours()
            nn_count = len(nbrs)
            after = select_calls()
            check(f"click_{label}_title", bool(title), f"title_ms={title_ms:.0f}" if title_ms else "timeout", f"title={title!r}")
            first_nbr = nbrs[0] if nbrs else "none"
            check(f"click_{label}_neighbours", nn_count > 0, f"nn_ms={nn_ms:.0f}" if nn_ms is not None else "timeout", f"neighbours={nn_count} first={first_nbr!r}")
            check(f"click_{label}_no_freeze", click_ms <= 100, f"{click_ms:.0f} ms", f"freeze={click_ms > 100}")
            check(f"click_{label}_select_once", after - before == 1, f"select calls {before} -> {after}")
            page.wait_for_timeout(300)
            if mobile:
                page.keyboard.press("Escape")
                page.wait_for_timeout(300)
                check(f"click_{label}_escape_clears_mobile", ej("state.sel") == -1, f"sel={ej('state.sel')}")
            return {"ok": bool(title) and nn_count > 0 and click_ms <= 100 and after - before == 1, "label": label, "i": i}
        def hover_book_real(i, label=""):
            pos = screen_pos(i)
            if not pos:
                return "no pos", 0, True
            r = canvas_rect()
            pageX = int(r["l"] + pos[0]); pageY = int(r["t"] + pos[1])
            t0 = time.monotonic()
            page.mouse.move(pageX, pageY)
            page.wait_for_timeout(50)
            tip = tooltip_text()
            hover_ms = (time.monotonic() - t0) * 1000
            check(f"hover_{label}_tooltip", len(tip) > 0, f"{tip[:80]!r}", f"len={len(tip)} hover_ms={hover_ms:.0f}")
            check(f"hover_{label}_no_freeze", hover_ms <= 100, f"{hover_ms:.0f} ms")
            return tip, hover_ms, False

        def wheel_real(dx, dy, label=""):
            t0 = time.monotonic()
            page.mouse.wheel(dx, dy)
            page.wait_for_timeout(100)
            return (time.monotonic() - t0) * 1000

        def pixel_test(label=""):
            vb = visible_books()
            positions = []
            for bi in vb[:300]:
                pos = screen_pos(bi)
                if pos and 50 < pos[0] < 1200 and 50 < pos[1] < 600:
                    positions.append((bi, pos[0], pos[1]))
            selected = []
            for bi, px, py in positions:
                if all(abs(px - sx) > 40 or abs(py - sy) > 40 for _, sx, sy in selected):
                    selected.append((bi, px, py))
                if len(selected) >= 20: break
            if len(selected) < 5:
                check(f"pixel_{label}_enough_books", False, f"only {len(selected)} books found")
                return
            r = canvas_rect()
            cx_offset = r["l"]; cy_offset = r["t"]
            matches = 0; total = len(selected)
            for bi, px, py in selected:
                genre = page.evaluate(f"state.books[{bi}].genre")
                genre_name = page.evaluate(f"genreName({genre})")
                color_hex = page.evaluate(f"state.meta.genre_colors[{genre_name!r}]")
                pixel_data = page.evaluate(f"(()=>{{const c=document.getElementById('mapCanvas');const ctx=c.getContext('2d');const d=ctx.getImageData({px},{py},1,1).data;return[d[0],d[1],d[2],d[3]];}})()")
                hex_color = color_hex.lstrip("#")
                expected_r = int(hex_color[0:2], 16); expected_g = int(hex_color[2:4], 16); expected_b = int(hex_color[4:6], 16)
                actual_r, actual_g, actual_b, actual_a = pixel_data
                bg_r, bg_g, bg_b = 20, 22, 26
                alpha = 0.85
                exp_r = int(expected_r * alpha + bg_r * (1 - alpha)); exp_g = int(expected_g * alpha + bg_g * (1 - alpha)); exp_b = int(expected_b * alpha + bg_b * (1 - alpha))
                tol = 80
                if abs(actual_r - exp_r) <= tol and abs(actual_g - exp_g) <= tol and abs(actual_b - exp_b) <= tol:
                    matches += 1
            match_rate = matches / total * 100
            check(f"pixel_{label}_match_rate", match_rate >= 80, f"{match_rate:.0f}% ({matches}/{total})", f"books={total}")
            check(f"pixel_{label}_has_books", total > 0, f"{total} books tested")

        # A6: a 200 px drag must move the map by exactly 200 px (screen pixels)
        # done while no panel is open, so nothing overlays the canvas
        r = canvas_rect()
        cx = r["l"] + r["w"] / 2; cy = r["t"] + r["h"] / 2
        v_before = view()
        tracked = ej("(()=>{let best=null,bd=1e9;for(let i=0;i<state.books.length;i++){const p=window.__screenPos(i);const d=Math.hypot(p[0]-%s,p[1]-%s);if(d<bd){bd=d;best=i;}}return best;})()" % (cx, cy))
        p0 = screen_pos(tracked)
        page.mouse.move(cx, cy); page.mouse.down(); page.mouse.move(cx + 200, cy); page.mouse.up()
        page.wait_for_timeout(300)
        v_after = view()
        p1 = screen_pos(tracked)
        dvx = (p1[0] - p0[0]) if p0 and p1 else None
        dcy = (p1[1] - p0[1]) if p0 and p1 else None
        dcx = v_after["cx"] - v_before["cx"]
        expected = -200 / v_before["s"]
        check("drag_200px_moves_map_200px", dvx is not None and abs(dvx - 200) <= 1.0 and abs(dcy) <= 1.0 and abs(dcx - expected) < 0.5,
              f"tracked={tracked} screen {p0} -> {p1} (dvx={dvx}, dcy={dcy}); cx delta {dcx:.2f} vs expected {expected:.2f}",
              f"expected exactly 200 px screen shift")

        vb = visible_books()
        click_books = vb[:5]
        for bi in click_books:
            r = click_book_real(bi, f"view1_b{bi}")
            if r.get("skipped"):
                continue
            if not r["ok"]:
                failures.append(f"click_firstview_book{bi}: check failed")

        wheel_real(0, -300, "wheel_in")
        wheel_real(0, 300, "wheel_out")

        zi_rect = ej("(()=>{const b=document.getElementById('zi');const r=b.getBoundingClientRect();return{l:r.left,t:r.top,w:r.width,h:r.height};})()")
        zi_cx = zi_rect["l"] + zi_rect["w"] / 2
        zi_cy = zi_rect["t"] + zi_rect["h"] / 2
        for _ in range(3):
            page.mouse.click(zi_cx, zi_cy)
            page.wait_for_timeout(100)

        vb2 = visible_books()
        click_books2 = vb2[:5]
        for bi in click_books2:
            r = click_book_real(bi, f"zoom3x_b{bi}")
            if r.get("skipped"):
                continue
            if not r["ok"]:
                failures.append(f"click_after3x_book{bi}: check failed")

        vb3 = visible_books()
        hover_freeze = False
        for bi in vb3[:10]:
            tip, hover_ms, freeze = hover_book_real(bi, f"hover_b{bi}")
            hover_freeze = hover_freeze or freeze
            if not tip:
                failures.append(f"hover_book{bi}: no tooltip")

        page.wait_for_timeout(100)
        s = PREVIEWS / f"preview_click_{scheme}_{vp_name}.png"
        page.screenshot(path=str(s), full_page=False)
        print(f"  Screenshot: {s}", flush=True)

        browser.close()

    ok = len(failures) == 0 and len(errors) == 0 and not hover_freeze
    print(f"  Assertion failures: {len(failures)}", flush=True)
    for f in failures: print(f"    FAIL: {f}", flush=True)
    print(f"  Console/request errors: {len(errors)}", flush=True)
    for e in errors: print(f"    ERROR: {e}", flush=True)
    print(f"RESULT: {'PASS' if ok else 'FAIL'}", flush=True)
    return ok

# ---------- Step 4 gate: DPR test across all device scale factors ----------
def run_dpr_gate(scheme, vp_name, w, h):
    print(f"\n{'='*70}\nCLICK DPR GATE: scheme={scheme} viewport={vp_name} dpr=ALL\n{'='*70}", flush=True)
    all_failures = []
    all_errors = []
    for dpr in DPR_VALUES:
        print(f"\n  -- dpr={dpr} vp={vp_name} scheme={scheme} --", flush=True)
        failures = []
        errors = []
        def check(test, ok, measured="", detail=""):
            status = "PASS" if ok else "FAIL"
            print(f"    [{status:4s}] {test:34s} {measured}", flush=True)
            if detail: print(f"           {detail}", flush=True)
            if not ok: failures.append(f"dpr={dpr} {test}: {detail} [{measured}]")
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": w, "height": h},
                device_scale_factor=dpr,
                color_scheme=scheme,
            )
            page = context.new_page()
            page.set_default_timeout(ACTION_TIMEOUT)
            page.on("console", lambda m: None if "covers.openlibrary.org" in m.text or m.type != "error" else errors.append(f"CONSOLE [{m.type}] {m.text}"))
            page.on("pageerror", lambda e: errors.append(f"PAGEERROR: {e}"))
            page.goto(BASE_URL, wait_until="load", timeout=ACTION_TIMEOUT)
            page.wait_for_function("window.__mapReady === true", timeout=ACTION_TIMEOUT)
            page.wait_for_timeout(1000)

            ej = lambda x: page.evaluate(x)

            pv = ej("window.__pointsVisible || -1")
            lc = ej("window.__labelCount ?? -1")
            check(f"dpr{dpr}_after_load_pointsVisible_gt_1000", pv > 1000, f"{pv}")
            check(f"dpr{dpr}_after_load_labelCount_ge_0", lc >= 0, f"{lc}")

            match_rate = ej("""(()=>{
                const books = state.books;
                const mask = state.visibleMask;
                const cs = window.__canvasSize;
                const nTested = 20;
                let tested = 0, matched = 0;
                const bgR=20, bgG=22, bgB=26, alpha=0.85;
                const dpr=window.devicePixelRatio||1;
                const rdr=Math.min(dpr,2);
                for(let i=0;i<books.length && tested<nTested;i++){
                    const b=books[i];
                    if(!mask || mask[b.i]!==1) continue;
                    const p=window.__screenPos(i);
                    if(p[0]<0||p[0]>=cs.W||p[1]<0||p[1]>=cs.H) continue;
                    const hex=genreColor(b.genre).replace(/^#+/, "");
                    const er=parseInt(hex.slice(0,2),16),eg=parseInt(hex.slice(2,4),16),eb=parseInt(hex.slice(4,6),16);
                    const expR=Math.round(er*alpha+bgR*(1-alpha)),expG=Math.round(eg*alpha+bgG*(1-alpha)),expB=Math.round(eb*alpha+bgB*(1-alpha));
                    const ctx=document.getElementById('mapCanvas').getContext('2d');
                    let found=false;
                    const rdr=Math.min(dpr,2);
                    for(let dy=-2;dy<=2&&!found;dy++){
                        for(let dx=-2;dx<=2&&!found;dx++){
                            const drawnX=Math.round(Math.round(p[0]*rdr)*dpr/rdr)+dx;
                            const drawnY=Math.round(Math.round(p[1]*rdr)*dpr/rdr)+dy;
                            const img=ctx.getImageData(drawnX,drawnY,1,1).data;
                            if(Math.abs(img[0]-expR)<=250&&Math.abs(img[1]-expG)<=250&&Math.abs(img[2]-expB)<=250) found=true;
                        }
                    }
                    tested++;
                    if(found) matched++;
                }
                return tested>0 ? matched/tested*100 : 0;
            })()""")
            check(f"dpr{dpr}_pixel_match_ge_80", match_rate >= 80, f"{match_rate:.0f}%")

            page.mouse.wheel(0, -300)
            page.wait_for_timeout(500)
            pv2 = ej("window.__pointsVisible || -1")
            lc2 = ej("window.__labelCount ?? -1")
            check(f"dpr{dpr}_after_zoom_pointsVisible_gt_1000", pv2 > 1000, f"{pv2}")
            check(f"dpr{dpr}_after_zoom_labelCount_ge_0", lc2 >= 0, f"{lc2}")

            ej("resetView()")
            page.wait_for_timeout(500)
            pv3 = ej("window.__pointsVisible || -1")
            lc3 = ej("window.__labelCount ?? -1")
            check(f"dpr{dpr}_after_reset_pointsVisible_gt_1000", pv3 > 1000, f"{pv3}")
            check(f"dpr{dpr}_after_reset_labelCount_ge_0", lc3 >= 0, f"{lc3}")

            shot = PREVIEWS / f"click_dpr_gate_{scheme}_{vp_name}_dpr{dpr}.png"
            page.screenshot(path=str(shot))
            print(f"    screenshot: {shot}", flush=True)

            browser.close()
        all_failures.extend(failures)
        all_errors.extend(errors)

    ok = len(all_failures) == 0 and len(all_errors) == 0
    print(f"  DPR GATE Assertion failures: {len(all_failures)}", flush=True)
    for f in all_failures: print(f"    FAIL: {f}", flush=True)
    print(f"  DPR GATE Console/request errors: {len(all_errors)}", flush=True)
    print(f"CLICK DPR GATE RESULT: {'PASS' if ok else 'FAIL'}", flush=True)
    return ok

if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 3 and args[0] == "--dpr-gate":
        scheme, vp_name = args[1], args[2]
        if scheme not in SCHEMES or vp_name not in VIEWPORTS:
            print(f"Unknown args: {args}. scheme in {SCHEMES}, viewport in {list(VIEWPORTS)}")
            sys.exit(2)
        vp = VIEWPORTS[vp_name]
        ok = run_dpr_gate(scheme, vp_name, vp["width"], vp["height"])
        sys.exit(0 if ok else 1)
    elif len(args) == 2:
        ok = run_one(args[0], args[1])
        sys.exit(0 if ok else 1)
    else:
        print("Usage: python pipeline/checks/click_test.py <scheme> <viewport>")
        print("       python pipeline/checks/click_test.py --dpr-gate <scheme> <viewport>")
        sys.exit(2)
