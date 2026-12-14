"""I1c: Real clicks on 30 books; print last 40 chars of each displayed blurb.
None may end mid-word; at least one must end with "…".
"""
import os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parents[2]
EXPECTED_ROOT = Path("D:/BooksVM").resolve()
if ROOT != EXPECTED_ROOT:
    print("ABORT root", ROOT, file=sys.stderr); sys.exit(1)
BASE_URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8001/web/index.html"
def ej(page, expr):
    return page.evaluate(expr)
def canvas_rect(page):
    return ej(page, "(()=>{const r=document.getElementById('mapCanvas').getBoundingClientRect();return{l:r.left,t:r.top,w:r.width,h:r.height};})()")
def get_screen_pos(page, i):
    return ej(page, f"window.__screenPos({i})")
def run():
    targets = {"Rise and Fall": 43762, "Life Is a Miracle": 31494, "The fire sermon": 17404, "The Rivalry": 24185}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width":1600,"height":900}, device_scale_factor=1)
        page = context.new_page()
        page.set_default_timeout(30000)
        page.goto(BASE_URL, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(500)
        # Build list of 30 books including the 4 targets
        visible = ej(page, "(()=>{const cs=window.__canvasSize;const out=[];for(let i=0;i<state.books.length;i++){const p=window.__screenPos(i);if(p[0]>=0&&p[0]<cs.W&&p[1]>=0&&p[1]<cs.H&&state.visibleMask&&state.visibleMask[i]===1)out.push(i);}return out;})()")
        book_list = list(targets.values())
        for b in visible:
            if b not in book_list:
                book_list.append(b)
            if len(book_list) >= 30:
                break
        visible = ej(page, "(()=>{const cs=window.__canvasSize;const out=[];for(let i=0;i<state.books.length;i++){const p=window.__screenPos(i);if(p[0]>=0&&p[0]<cs.W&&p[1]>=0&&p[1]<cs.H&&state.visibleMask&&state.visibleMask[i]===1)out.push(i);}return out;})()")
        book_list = list(targets.values())
        for b in visible:
            if b not in book_list:
                book_list.append(b)
        print(f"I1C: pool of {len(book_list)} books, clicking until 30 distinct selections", flush=True)
        all_ok = True
        any_ellipsis = False
        results = []
        tested = 0
        tried = set()
        while tested < 30:
            # pick next un-tried book
            cand = None
            for b in book_list:
                if b not in tried:
                    cand = b
                    break
            if cand is None:
                print(f"  Pool exhausted at {tested} tested", flush=True)
                break
            tried.add(cand)
            bi = cand
            pos = get_screen_pos(page, bi)
            if not pos:
                continue
            sx, sy = float(pos[0]), float(pos[1])
            r = canvas_rect(page)
            page.mouse.click(r["l"]+sx, r["t"]+sy)
            page.wait_for_timeout(700)
            sel = ej(page, "state.sel")
            if sel != bi:
                continue
            tested += 1
            raw_blurb = ej(page, f"state.books[{bi}].blurb") or ""
            blurb = ej(page, "(()=>{const p=document.querySelector('#sideContent p[style*=\"text-align:left;margin:10px 0\"]');return p?p.textContent:'';})()")
            title = ej(page, f"state.books[{bi}].title")
            last40 = blurb[-40:] if blurb else "(none)"
            # mid-word cut only counts when raw blurb was >= 195 and got truncated
            raw_len = len(raw_blurb)
            ends_midword = (raw_len >= 195) and bool(blurb) and blurb[-1].isalnum()
            has_ellipsis = blurb.endswith("\u2026")
            if has_ellipsis:
                any_ellipsis = True
            if ends_midword:
                all_ok = False
            results.append((tested, bi, title, last40, ends_midword, has_ellipsis, len(blurb)))
            print(f"  [{tested}] book={bi} title={title!r} len={len(blurb)} last40={last40!r} midword={ends_midword} ellipsis={has_ellipsis}", flush=True)
            # refresh visible pool after zoom
            new_visible = ej(page, "(()=>{const cs=window.__canvasSize;const out=[];for(let i=0;i<state.books.length;i++){const p=window.__screenPos(i);if(p[0]>=0&&p[0]<cs.W&&p[1]>=0&&p[1]<cs.H&&state.visibleMask&&state.visibleMask[i]===1)out.push(i);}return out;})()")
            for b in new_visible:
                if b not in book_list:
                    book_list.append(b)
        print(f"\nI1C RESULT: {'PASS' if all_ok and any_ellipsis else 'FAIL'}", flush=True)
        print(f"  midword cuts: {sum(1 for r in results if r[4])} (target 0)", flush=True)
        print(f"  ends with ellipsis: {any_ellipsis} (target True)", flush=True)
        browser.close()
    return 0 if (all_ok and any_ellipsis) else 1
if __name__ == "__main__":
    sys.exit(run())
