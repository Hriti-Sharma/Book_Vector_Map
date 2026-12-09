"""N5/R1: frame-time measurement at 4x CPU throttling (and unthrottled).
Reports average, p95 and max frame time during a scripted pan/zoom sequence,
plus the average full-render time (window.__frameProfile.full), at 390x844 and 1600x900.
Also prints the per-frame time split (points / labels / bitmap / clear / dom / other)
exposed by the page as window.__frameProfile.
Usage: python pipeline/checks/n5_perf.py <base_url>
"""
from __future__ import annotations

import math, os, sys, statistics
from pathlib import Path
from playwright.sync_api import sync_playwright

INIT_SCRIPT = r"""
window.__frameDurations = [];
(function () {
    var orig = window.requestAnimationFrame.bind(window);
    window.requestAnimationFrame = function (cb) {
        var wrapped = function (t) {
            var t0 = performance.now();
            cb(t);
            window.__frameDurations.push(performance.now() - t0);
        };
        return orig(wrapped);
    };
})();
"""

VIEWPORTS = {"390x844": {"width": 390, "height": 844}, "1600x900": {"width": 1600, "height": 900}}


def p95(xs):
    xs = sorted(xs)
    if not xs:
        return 0.0
    k = math.ceil(0.95 * len(xs)) - 1
    return xs[max(0, k)]


def mean(xs):
    return statistics.mean(xs) if xs else 0.0


def maxv(xs):
    return max(xs) if xs else 0.0


def run_one(vp_name, base, throttle):
    vp = VIEWPORTS[vp_name]
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--disable-features=VizDisplayCompositor"])
        context = browser.new_context(viewport=vp, color_scheme="light")
        page = context.new_page()
        page.add_init_script(INIT_SCRIPT)
        page.set_default_timeout(60000)
        session = context.new_cdp_session(page)
        page.goto(base, wait_until="load", timeout=60000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(800)
        session.send("Emulation.setCPUThrottlingRate", {"rate": 4 if throttle else 1})
        # warm-up frame
        page.evaluate("scheduleRender()")
        page.wait_for_timeout(300)
        page.evaluate("window.__frameDurations = []; window.__frameProfile = {points:0,labels:0,bitmap:0,clear:0,full:0,dom:0,count:0,fullCount:0,other:0,frend:0}")
        page.wait_for_timeout(300)

        def click(sel):
            page.locator(sel).click()
            page.wait_for_timeout(150)

        # Zoom in once to get more points on screen
        click("#zi")

        # Sustained pan back and forth across the canvas to generate 120+ frames
        page.evaluate("""(() => {
            let count = 0;
            const maxCount = 300;
            const dx = 0.05;
            function frame() {
                view.cx += (count < maxCount/2) ? dx : -dx;
                scheduleRender();
                count++;
                if (count < maxCount) requestAnimationFrame(frame);
            }
            requestAnimationFrame(frame);
        })()""")
        page.wait_for_timeout(8000)

        prof = page.evaluate("window.__frameProfile")
        durs = page.evaluate("window.__frameDurations")
        browser.close()
    durs = [d for d in durs if isinstance(d, (int, float))]
    return {
        "n": len(durs), "avg": mean(durs), "p95": p95(durs), "max": maxv(durs),
        "profile": prof or {},
    }


if __name__ == "__main__":
    base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8001/web/index.html"
    print(f"R1/N5 perf against {base}")
    print(f"{'viewport':<12}{'throttle':<10}{'frames':<8}{'avg(ms)':<10}{'p95(ms)':<10}{'max(ms)':<10}{'fullAvg(ms)':<12}{'fullN':<7}")
    for vp_name in VIEWPORTS:
        for throttle in (True, False):
            row = run_one(vp_name, base, throttle)
            prof = row["profile"]
            full_avg = (prof["frend"] / prof["fullCount"]) if prof.get("fullCount") else 0.0
            print(f"{vp_name:<12}{'4x' if throttle else '1x':<10}{row['n']:<8}{row['avg']:<10.2f}{row['p95']:<10.2f}{row['max']:<10.2f}{full_avg:<12.2f}{int(prof.get('fullCount',0)):<7}")
            if prof.get("count"):
                n = prof["count"]
                print(f"{'':<12}{'':<10}{'split ms/frame:':<8}{prof['points']/n:<10.2f}{prof['labels']/n:<10.2f}{prof['bitmap']/n:<10.2f}{prof['clear']/n:<10.2f}{prof['dom']/n:<12.2f}{prof['other']/n:<7.2f} (points/labels/bitmap/clear/dom/other)")
