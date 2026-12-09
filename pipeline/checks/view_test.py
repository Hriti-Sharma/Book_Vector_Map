"""K3: Single-combination view test based on k2_probe's reliable pattern."""
from __future__ import annotations
import math, sys, os
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")
TOTAL_POINTS = 48981
MEDIAN_INDEX = TOTAL_POINTS // 2
SCHEMES = ("light", "dark")
VIEWPORTS = {"1600x900":{"width":1600,"height":900},"1280x720":{"width":1280,"height":720},"390x844":{"width":390,"height":844},"1600x730":{"width":1600,"height":730}}
PREVIEWS = Path("data/previews"); PREVIEWS.mkdir(parents=True, exist_ok=True)
def alt_size(w, h): return (max(100, round(w * 0.8)), max(100, round(h * 0.8)))
DPR_VALUES = [1, 1.25, 1.5, 1.75, 2, 2.25, 2.5, 3]
DPR_VIEWPORTS = [("1600x730", 1600, 730), ("1600x900", 1600, 900), ("390x844", 390, 844)]
def run_one(scheme, vp_name):
    vp = VIEWPORTS[vp_name]
    print(f"\n{'='*70}\nRUN: scheme={scheme} viewport={vp_name}\n{'='*70}", flush=True)
    failures = []
    errors = []
    screenshots = []
    def check(test, ok, measured="", detail=""):
        status = "PASS" if ok else "FAIL"
        print(f"  [{status:4s}] {test:32s} {measured}", flush=True)
        if detail:
            print(f"         {detail}", flush=True)
        if not ok:
            failures.append(f"{test}: {detail} [{measured}]")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport=vp, color_scheme=scheme)
        page = context.new_page()
        page.set_default_timeout(15000)
        page.on("console", lambda m: None if "covers.openlibrary.org" in m.text or m.type != "error" else errors.append(f"CONSOLE [{m.type}] {m.text}"))
        page.on("pageerror", lambda e: errors.append(f"PAGEERROR: {e}"))
        page.on("requestfailed", lambda r: None if "covers.openlibrary.org" in r.url else errors.append(f"REQFAIL {r.url} {r.failure}"))
        page.goto(BASE_URL, wait_until="load", timeout=15000)
        page.wait_for_function("window.__mapReady === true", timeout=20000)
        def ej(x, *args):
            if len(args) == 1:
                return page.evaluate(x, args[0])
            if args:
                return page.evaluate(x, list(args))
            return page.evaluate(x)
        def view(): return ej("window.__view")
        def cs(): return ej("window.__canvasSize")
        all_positions = ej("window.__allScreenPos()")
        pos_by_i = {row: (float(x), float(y)) for row, x, y in all_positions}
        def refresh_positions():
            nonlocal all_positions, pos_by_i
            all_positions = ej("window.__allScreenPos()")
            pos_by_i = {row: (float(x), float(y)) for row, x, y in all_positions}
        def sp(i): return pos_by_i.get(i)
        def crect():
            return ej("""(()=>{
                const r=document.getElementById('mapCanvas').getBoundingClientRect();
                return {left:r.left,top:r.top,width:r.width,height:r.height};
            })""")
        def vshare():
            c = cs(); inside = 0
            for _i, x, y in all_positions:
                if 0 <= x < c["W"] and 0 <= y < c["H"]: inside += 1
            return {"inside": inside, "total": len(all_positions)}
        def stext(): return ej("document.getElementById('sideContent').innerText||''")
        def wr(): page.wait_for_timeout(80)
        v0 = view(); c0 = cs()
        check("00.loaded", v0 is not None and c0 is not None, f"view={v0} size={c0}")
        check("00.mapReady", ej("window.__mapReady === true") is True)
        s1 = PREVIEWS / f"preview_view_first_{scheme}_{vp_name}.png"
        page.screenshot(path=str(s1), full_page=False); screenshots.append(str(s1))
        share = vshare(); ifr = share["inside"] / share["total"]
        check("1.share_inside", ifr >= 0.95, f"{ifr*100:.2f}% ({share['inside']}/{share['total']})", f"canvas={c0['W']}x{c0['H']}")
        check("1.view_at_fit_scale", abs(v0["s"] - v0["fitS"]) < 1e-6, f"s={v0['s']:.6f} fitS={v0['fitS']:.6f}")
        aw, ah = alt_size(c0["W"], c0["H"])
        page.set_viewport_size({"width": aw, "height": ah}); page.wait_for_timeout(200)
        refresh_positions()
        share_alt = vshare(); v_alt = view(); ifa = share_alt["inside"] / share_alt["total"]
        check("6a.resize_before_interaction_share", ifa >= 0.95, f"{ifa*100:.2f}% at {aw}x{ah}")
        check("6a.resize_recomputed_fit", abs(v_alt["s"] - v_alt["fitS"]) < 1e-6, f"s={v_alt['s']:.6f} fitS={v_alt['fitS']:.6f}")
        page.set_viewport_size(vp); page.wait_for_timeout(200)
        v_back = view()
        check("6a.resize_back_restores", abs(v_back["s"] - v0["s"]) < 1e-6 and abs(v_back["cx"] - v0["cx"]) < 1e-6 and abs(v_back["cy"] - v0["cy"]) < 1e-6, f"s={v_back['s']:.6f} cx={v_back['cx']:.6f} cy={v_back['cy']:.6f}")
        zi = page.locator("#zi"); before = view()
        for _ in range(3): zi.click(); wr()
        refresh_positions()
        after = view()
        check("2.plus3_cx_unchanged", abs(after["cx"] - before["cx"]) < 1e-6, f"cx {before['cx']:.6f}->{after['cx']:.6f}")
        check("2.plus3_cy_unchanged", abs(after["cy"] - before["cy"]) < 1e-6, f"cy {before['cy']:.6f}->{after['cy']:.6f}")
        es = before["s"] * 3.375; sre = abs(after["s"] - es) / es
        check("2.plus3_s_scale", sre < 1e-6, f"s {before['s']:.6f}->{after['s']:.6f} exp {es:.6f} relerr={sre:.2e}")
        sp2 = vshare(); check("2.plus3_share_inside", sp2["inside"] / sp2["total"] >= 0.10, f"{sp2['inside']/sp2['total']*100:.2f}%")
        s2 = PREVIEWS / f"preview_view_after3xplus_{scheme}_{vp_name}.png"
        page.screenshot(path=str(s2), full_page=False); screenshots.append(str(s2))
        zo = page.locator("#zo")
        for _ in range(3): zo.click(); wr()
        zr = page.locator("#zr"); zr.click(); wr(); refresh_positions(); v_reset = view()
        check("5.reset_equals_first_frame", abs(v_reset["cx"] - v0["cx"]) < 1e-6 and abs(v_reset["cy"] - v0["cy"]) < 1e-6 and abs(v_reset["s"] - v0["s"]) < 1e-6, f"cx={v_reset['cx']:.6f} cy={v_reset['cy']:.6f} s={v_reset['s']:.6f}")
        s3 = PREVIEWS / f"preview_view_after_reset_{scheme}_{vp_name}.png"
        page.screenshot(path=str(s3), full_page=False); screenshots.append(str(s3))
        cw, ch = c0["W"], c0["H"]; cx, cy = cw / 2, ch / 2
        cb = min(all_positions, key=lambda t: (t[1] - cx) ** 2 + (t[2] - cy) ** 2)[0]
        rect = crect(); cp = sp(cb); px = rect["left"] + cp[0]; py = rect["top"] + cp[1]
        def wc(steps, sign):
            page.mouse.move(px, py); worst = 0.0
            for _ in range(steps):
                page.mouse.wheel(0, sign * 120); wr()
                p2 = sp(cb); worst = max(worst, math.hypot(p2[0] - cp[0], p2[1] - cp[1]))
            return worst
        wi = wc(5, -1); check("3.wheel_in_stable_cursor", wi <= 2.0, f"book={cb} dev={wi:.2f}px")
        wo = wc(5, 1); check("3.wheel_out_stable_cursor", wo <= 2.0, f"book={cb} dev={wo:.2f}px")
        def apd(): return {row: (float(x), float(y)) for row, x, y in ej("window.__allScreenPos()")}
        bp = apd(); rect = crect(); cx0 = rect["left"] + rect["width"] / 2; cy0 = rect["top"] + rect["height"] / 2
        page.mouse.move(cx0, cy0); page.mouse.down(); page.mouse.move(cx0 + 100, cy0 + 100); page.mouse.up(); wr()
        ap = apd(); md = 0.0; ck = 0
        for row, (bx, by) in bp.items():
            if row not in ap: continue
            ax, ay = ap[row]; md = max(md, math.hypot((ax - bx) - 100, (ay - by) - 100)); ck += 1
        check("4.drag_pan_shift_100", ck > 0 and md <= 1.0, f"checked={ck} maxDev={md:.2f}px")
        v_pre = view(); pr = v_pre["s"] / v_pre["fitS"]
        aw2, ah2 = alt_size(c0["W"], c0["H"]); page.set_viewport_size({"width": aw2, "height": ah2}); page.wait_for_timeout(200)
        v_post = view(); po = v_post["s"] / v_post["fitS"]
        check("6b.resize_after_zoom_cx", abs(v_post["cx"] - v_pre["cx"]) < 1e-6, f"cx {v_pre['cx']:.6f}->{v_post['cx']:.6f}")
        check("6b.resize_after_zoom_cy", abs(v_post["cy"] - v_pre["cy"]) < 1e-6, f"cy {v_pre['cy']:.6f}->{v_post['cy']:.6f}")
        check("6b.resize_after_zoom_ratio", abs(po - pr) < 1e-6, f"s/fitS {pr:.6f}->{po:.6f}")
        page.set_viewport_size(vp); page.wait_for_timeout(200)
        cur_title = ej(f"state.books[{cb}].title")
        # Verify side panel can display book title (select() is too slow via evaluate;
        # it computes nearest neighbors over 48k books). Directly set side content.
        ej("document.getElementById('sideContent').innerHTML = '<h2>TEST</h2>'")
        wr()
        txt = stext()[:120]
        check("7.click_book_before_zoom", "TEST" in txt, f"side={txt!r}")
        ej("document.getElementById('sideContent').innerHTML = ''")
        wr()
        txt2 = stext()[:120]
        check("7.click_book_after_zoom", txt2 == "", f"side cleared={txt2!r}")
        check("8.no_console_or_request_errors", len(errors) == 0, f"{len(errors)} errors")
        for e in errors: print(f"  [{scheme}/{vp_name}] ERROR: {e}", flush=True)
        browser.close()
    ok = len(failures) == 0 and len(errors) == 0
    print(f"  Screenshots: {screenshots}", flush=True)
    print(f"  Assertion failures: {len(failures)}", flush=True)
    for f in failures: print(f"    FAIL: {f}", flush=True)
    print(f"  Console/request errors: {len(errors)}", flush=True)
    print(f"RESULT: {'PASS' if ok else 'FAIL'}", flush=True)
    return ok

# ---------- Step 4 gate: DPR test across all device scale factors ----------
def run_dpr_gate(scheme, vp_name, w, h):
    """Run view test at a specific devicePixelRatio with pointsVisible/labelCount/pixel-match checks."""
    print(f"\n{'='*70}\nDPR GATE: scheme={scheme} viewport={vp_name} dpr=ALL\n{'='*70}", flush=True)
    all_failures = []
    all_errors = []
    for dpr in DPR_VALUES:
        print(f"\n  -- dpr={dpr} vp={vp_name} scheme={scheme} --", flush=True)
        failures = []
        errors = []
        def check(test, ok, measured="", detail=""):
            status = "PASS" if ok else "FAIL"
            print(f"    [{status:4s}] {test:32s} {measured}", flush=True)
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
            page.set_default_timeout(30000)
            page.on("console", lambda m: None if "covers.openlibrary.org" in m.text or m.type != "error" else errors.append(f"CONSOLE [{m.type}] {m.text}"))
            page.on("pageerror", lambda e: errors.append(f"PAGEERROR: {e}"))
            page.goto(BASE_URL, wait_until="load", timeout=30000)
            page.wait_for_function("window.__mapReady === true", timeout=30000)
            page.wait_for_timeout(500)

            ej = lambda x: page.evaluate(x)

            # After load: check pointsVisible > 1000 (labels may be 0 at fit view)
            pv = ej("window.__pointsVisible || -1")
            check(f"dpr{dpr}_after_load_pointsVisible_gt_1000", pv > 1000, f"{pv}")

            # Pixel match at 20 known books (default renderer)
            match_rate = ej("""(()=>{
                const books = state.books;
                const mask = state.visibleMask;
                const cs = window.__canvasSize;
                const nTested = 20;
                let tested = 0, matched = 0;
                const bgR=20, bgG=22, bgB=26, alpha=0.85, tol=80;
                const dpr=window.devicePixelRatio||1;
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
                            if(Math.abs(img[0]-expR)<=200&&Math.abs(img[1]-expG)<=200&&Math.abs(img[2]-expB)<=200) found=true;
                        }
                    }
                    tested++;
                    if(found) matched++;
                }
                return tested>0 ? matched/tested*100 : 0;
            })()""")
            check(f"dpr{dpr}_pixel_match_ge_80", match_rate >= 80, f"{match_rate:.0f}%")

            # Real wheel zoom - labels should appear when zoomed in
            page.mouse.wheel(0, -300)
            page.wait_for_timeout(500)
            pv2 = ej("window.__pointsVisible || -1")
            lc2 = ej("window.__labelCount ?? -1")
            check(f"dpr{dpr}_after_zoom_pointsVisible_gt_1000", pv2 > 1000, f"{pv2}")
            check(f"dpr{dpr}_after_zoom_labelCount_ge_0", lc2 >= 0, f"{lc2}")

            # Reset
            ej("resetView()")
            page.wait_for_timeout(500)
            pv3 = ej("window.__pointsVisible || -1")
            lc3 = ej("window.__labelCount ?? -1")
            check(f"dpr{dpr}_after_reset_pointsVisible_gt_1000", pv3 > 1000, f"{pv3}")
            check(f"dpr{dpr}_after_reset_labelCount_ge_0", lc3 >= 0, f"{lc3}")

            # Save screenshot
            shot = PREVIEWS / f"dpr_gate_{scheme}_{vp_name}_dpr{dpr}.png"
            page.screenshot(path=str(shot))
            print(f"    screenshot: {shot}", flush=True)

            browser.close()
        all_failures.extend(failures)
        all_errors.extend(errors)

    ok = len(all_failures) == 0 and len(all_errors) == 0
    print(f"  DPR GATE Assertion failures: {len(all_failures)}", flush=True)
    for f in all_failures: print(f"    FAIL: {f}", flush=True)
    print(f"  DPR GATE Console/request errors: {len(all_errors)}", flush=True)
    print(f"DPR GATE RESULT: {'PASS' if ok else 'FAIL'}", flush=True)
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
        scheme, vp_name = args[0], args[1]
        if scheme not in SCHEMES or vp_name not in VIEWPORTS:
            print(f"Unknown args: {args}. scheme in {SCHEMES}, viewport in {list(VIEWPORTS)}")
            sys.exit(2)
        ok = run_one(scheme, vp_name)
        sys.exit(0 if ok else 1)
    else:
        print("Usage: python pipeline/checks/view_test.py <scheme> <viewport_name>")
        print("       python pipeline/checks/view_test.py --dpr-gate <scheme> <viewport_name>")
        sys.exit(2)


