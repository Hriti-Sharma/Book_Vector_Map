"""A1: Side panel must be a visible, readable card after a real click.
Run: python pipeline/checks/a1_panel_test.py <scheme> <viewport>
"""
from __future__ import annotations
import os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")
SCHEMES = ("light", "dark")
VIEWPORTS = {"1600x900": {"width": 1600, "height": 900}, "390x844": {"width": 390, "height": 844}}
PREVIEWS = Path("data/previews"); PREVIEWS.mkdir(parents=True, exist_ok=True)

def rel_luminance(r, g, b):
    def lin(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)

def contrast_ratio(c1, c2):
    l1, l2 = rel_luminance(*c1), rel_luminance(*c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)

def parse_rgb(s):
    s = s.strip()
    if s.startswith("rgba") or s.startswith("rgb"):
        nums = [float(n) for n in s[s.index("(") + 1:s.index(")")].split(",")[:3]]
        return tuple(nums)
    return (255, 255, 255)
def run_one(scheme, vp_name):
    vp = VIEWPORTS[vp_name]
    print(f"\n{'='*70}\nA1 PANEL TEST: scheme={scheme} viewport={vp_name}\n{'='*70}", flush=True)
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
        def canvas_rect():
            return ej("(()=>{const r=document.getElementById('mapCanvas').getBoundingClientRect();return{l:r.left,t:r.top,w:r.width,h:r.height};})()")

        cr = canvas_rect()
        book = ej("(()=>{const out=[];for(let i=0;i<state.books.length;i++){const p=window.__screenPos(i);if(p&&p[0]>=0&&p[0]<%s&&p[1]>=0&&p[1]<%s)out.push([i,p[0],p[1]]);}return out[0];})()" % (cr["w"], cr["h"]))
        if not book:
            browser.close(); print("RESULT: FAIL (no on-screen book)"); return False
        i, bx, by = book
        title_expected = ej(f"state.books[{i}].title")
        print(f"  clicking book {i}: {title_expected!r} at ({bx:.0f},{by:.0f})", flush=True)
        page.mouse.click(cr["l"] + bx, cr["t"] + by)
        page.wait_for_timeout(400)

        d = ej("""(()=>{
            const panel = document.getElementById('side');
            const title = panel.querySelector('h2');
            const prect = panel.getBoundingClientRect();
            const trect = title.getBoundingClientRect();
            const center = {x: trect.left + trect.width/2, y: trect.top + trect.height/2};
            const efp = document.elementFromPoint(center.x, center.y);
            const cs = getComputedStyle(panel);
            const tcs = getComputedStyle(title);
            return {
                panel: {l:prect.left,t:prect.top,w:prect.width,h:prect.height},
                title: {l:trect.left,t:trect.top,w:trect.width,h:trect.height},
                outerHTML_len: panel.outerHTML.length,
                innerText: panel.innerText,
                titleText: title.textContent,
                color: tcs.color, backgroundColor: cs.backgroundColor, opacity: cs.opacity,
                visibility: cs.visibility, display: cs.display, overflow: cs.overflow, zIndex: cs.zIndex,
                elementFromPoint: efp ? efp.tagName + (efp.id ? '#'+efp.id : '') + (efp.className ? '.'+efp.className.split(' ').join('.') : '') + ' sametitle=' + (efp === title) : null,
                elementFromPointIsTitle: efp === title
            };
        })()""")
        print(f"  panel diag: {d}", flush=True)
        prect = d["panel"]
        ok = prect["w"] > 0 and prect["h"] > 0
        check("panel.visible_card", ok, f"{prect['w']:.0f}x{prect['h']:.0f} at ({prect['l']:.0f},{prect['t']:.0f})")

        check("panel.innerText_has_title", title_expected in (d["innerText"] or ""), f"len={len(d['innerText'] or '')}", f"head={d['innerText'][:80]!r}")

        bg = parse_rgb(d["backgroundColor"])
        fg = parse_rgb(d["color"])
        ratio = contrast_ratio(fg, bg)
        check("panel.title_contrast_ge_4.5", ratio >= 4.5, f"{ratio:.2f}:1", f"fg={d['color']} bg={d['backgroundColor']}")

        check("panel.elementFromPoint_is_title", d["elementFromPointIsTitle"] is True, d["elementFromPoint"] or "null")

        out = PREVIEWS / f"panel_{scheme}_{vp_name}.png"
        page.screenshot(path=str(out), clip={"x": prect["l"], "y": prect["t"], "width": prect["w"], "height": prect["h"]})
        img = Image.open(out).convert("RGB")
        px = list(img.getdata())
        corners = [px[0], px[-1], px[img.width - 1], px[img.width * img.height - img.width]]
        bg_sample = max(set(corners), key=corners.count)
        diff = 0
        for pxl in px:
            if abs(pxl[0] - bg_sample[0]) > 40 or abs(pxl[1] - bg_sample[1]) > 40 or abs(pxl[2] - bg_sample[2]) > 40:
                diff += 1
        check("panel.non_background_pixels", diff > 1000, f"{diff} px", f"bg={bg_sample} size={img.size}")

        nn = ej("Array.from(document.getElementById('sideContent').querySelectorAll('.nn')).map(b=>b.innerText).filter(t=>t.trim().length>0)")
        check("panel.at_least_3_neighbours", len(nn) >= 3, f"{len(nn)} rows", f"{nn[:3]}")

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
        print("Usage: python pipeline/checks/a1_panel_test.py <scheme> <viewport>")
        sys.exit(2)
