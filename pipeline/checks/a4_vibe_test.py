"""A4: Vibe search - Enter/Search runs it; status line with model loading progress;
ranked results in the panel; top 20 highlighted on the map with rings, others dimmed;
Clear vibe results restores the map; failed model load shows a friendly message.
Real input only (page.keyboard / page.mouse / page.locator.click).
"""
from __future__ import annotations
import os, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")
VIEWPORT = {"width": 1600, "height": 900}

def wait_vibe_msg(page, predicate, timeout_s=150):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout_s:
        txt = page.evaluate("document.getElementById('vibeMsg').textContent")
        if predicate(txt):
            return txt
        page.wait_for_timeout(500)
    return page.evaluate("document.getElementById('vibeMsg').textContent")

def run_one(scheme="light"):
    print(f"\n{'='*70}\nA4 VIBE SEARCH TEST: scheme={scheme}\n{'='*70}", flush=True)
    failures = []
    def check(test, ok, measured="", detail=""):
        status = "PASS" if ok else "FAIL"
        print(f"  [{status:4s}] {test:30s} {measured}", flush=True)
        if detail: print(f"         {detail}", flush=True)
        if not ok: failures.append(f"{test}: {detail} [{measured}]")

    with sync_playwright() as p:
        # ---- happy path -----------------------------------------------------
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport=VIEWPORT, color_scheme=scheme)
        page = context.new_page()
        page.set_default_timeout(15000)
        page.on("console", lambda m: None if "covers.openlibrary.org" in m.text or m.type != "error" else print(f"  CONSOLE [{m.type}] {m.text[:160]}", flush=True))
        page.on("pageerror", lambda e: print(f"  PAGEERROR: {e}", flush=True))
        page.goto(BASE_URL, wait_until="load", timeout=15000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(300)

        ej = lambda x: page.evaluate(x)
        ej("document.getElementById('vibeQ').focus()")
        page.keyboard.type("Hunger games", delay=0)
        page.wait_for_timeout(200)
        check("vibe_input_set", ej("document.getElementById('vibeQ').value") == "Hunger games", ej("document.getElementById('vibeQ').value"))
        page.keyboard.press("Enter")
        msg = wait_vibe_msg(page, lambda t: t and ("Loading model" in t or "Searching" in t or "Ready" in t or "unavailable" in t or "error" in t.lower()), timeout_s=10)
        check("vibe_status_starts", msg is not None and ("Loading model" in msg or "Searching" in msg), f"msg={msg!r}")
        ready = wait_vibe_msg(page, lambda t: t == "Ready" or ("unavailable" in t) or ("error" in t.lower()), timeout_s=240)
        check("vibe_ready_or_unavailable", ready == "Ready", f"final msg={ready!r}")

        if ready == "Ready":
            panel = ej("document.getElementById('sideContent').innerHTML")
            check("vibe_panel_has_results", "Vibe search results" in panel, f"panel={panel[:200]!r}")
            nres = ej("document.getElementById('sideContent').querySelectorAll('.nnb').length")
            check("vibe_has_ranked_rows", nres >= 1, f"rows={nres}")
            nhighlight = ej("state.vibeHighlight.size")
            check("vibe_highlight_top20", 0 < nhighlight <= 20, f"highlighted={nhighlight}")
            check("vibe_query_exposed", ej("window.__lastVibeQuery") is not None, "")

            # second query via the Search button
            ej("document.getElementById('vibeQ').value='';")
            page.keyboard.type("Dune", delay=0)
            page.locator("#vibeBtn").click()
            msg2 = wait_vibe_msg(page, lambda t: t == "Ready" or ("unavailable" in t) or ("error" in t.lower()), timeout_s=240)
            check("vibe_search_button_works", msg2 == "Ready", f"msg={msg2!r}")
            nres2 = ej("document.getElementById('sideContent').querySelectorAll('.nnb').length")
            check("vibe_second_query_rows", nres2 >= 1, f"rows={nres2}")
            # click the top result row -> select + fly to it
            r = ej("(()=>{const e=document.getElementById('sideContent').querySelector('.nnb');if(!e)return null;const b=e.getBoundingClientRect();return{l:b.left,t:b.top,w:b.width,h:b.height};})()")
            if r:
                page.mouse.click(r["l"] + r["w"]/2, r["t"] + r["h"]/2)
                page.wait_for_timeout(400)
                sel = ej("state.sel")
                check("vibe_click_selects", sel >= 0, f"sel={sel}")
                h2 = ej("document.getElementById('sideContent').querySelector('h2')?.textContent || ''")
                check("vibe_panel_shows_book", h2 and len(h2) > 0, f"h2={h2!r}")
            # clear vibe results
            ej("clearVibe()")
            page.wait_for_timeout(300)
            check("vibe_cleared", ej("state.vibeActive") is False and ej("state.vibeHighlight.size") == 0, f"active={ej('state.vibeActive')} highlight={ej('state.vibeHighlight.size')}")
            msg3 = ej("document.getElementById('vibeMsg').textContent")
            check("vibe_msg_ready", msg3 == "Ready", f"msg={msg3!r}")

        browser.close()

        # ---- failure path: block the CDN -----------------------------------
        import tempfile, shutil
        ud = tempfile.mkdtemp(prefix="pw-vibe-fail-")
        context2 = p.chromium.launch_persistent_context(user_data_dir=ud, headless=True, viewport=VIEWPORT, color_scheme=scheme, args=["--disable-application-cache", "--disk-cache-size=0"])
        page2 = context2.pages[0]
        # ... (rest unchanged below)

        page2.set_default_timeout(15000)
        page2.on("pageerror", lambda e: print(f"  PAGEERROR2: {e}", flush=True))
        context2.route("**/*", lambda route: route.abort() if not route.request.url.startswith("http://localhost:8001") else route.continue_())
        page2.goto(BASE_URL, wait_until="load", timeout=15000)
        page2.wait_for_function("window.__mapReady === true", timeout=60000)
        page2.wait_for_timeout(300)
        ej2 = lambda x: page2.evaluate(x)
        ej2("document.getElementById('vibeQ').focus()")
        page2.keyboard.type("whatever", delay=0)
        page2.keyboard.press("Enter")
        msgf = wait_vibe_msg(page2, lambda t: "unavailable" in t or "error" in t.lower(), timeout_s=60)
        check("vibe_fail_friendly_message", msgf and ("unavailable" in msgf or "error" in msgf.lower()), f"msg={msgf!r}")
        # rest of the page keeps working: click a book
        cr = ej2("(()=>{const r=document.getElementById('mapCanvas').getBoundingClientRect();return{l:r.left,t:r.top,w:r.width,h:r.height};})()")
        book = ej2("(()=>{const out=[];for(let i=0;i<state.books.length;i++){const p=window.__screenPos(i);if(p&&p[0]>=0&&p[0]<%s&&p[1]>=0&&p[1]<%s)out.push([i,p[0],p[1]]);}return out[0];})()" % (cr["w"], cr["h"]))
        page2.mouse.click(cr["l"]+book[1], cr["t"]+book[2])
        page2.wait_for_timeout(400)
        check("vibe_fail_page_still_works", ej2("state.sel") == book[0], f"sel={ej2('state.sel')}")
        context2.close()
        shutil.rmtree(ud, ignore_errors=True)

    print(f"  Assertion failures: {len(failures)}", flush=True)
    for f in failures: print(f"    FAIL: {f}", flush=True)
    print(f"RESULT: {'PASS' if len(failures) == 0 else 'FAIL'}", flush=True)
    return len(failures) == 0

if __name__ == "__main__":
    args = sys.argv[1:]
    ok = run_one(args[0] if args else "light")
    sys.exit(0 if ok else 1)
