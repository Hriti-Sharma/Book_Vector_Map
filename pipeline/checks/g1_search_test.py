"""G1: Title search results - real typing tests against prefix files only (no shard).
Usage: python pipeline/checks/g1_search_test.py [BASE_URL]
Tests: "The Rivalry", "Hunger", "Atomic", "Dune", "zzzz".
Prints every row's text (none empty, none "—").
"""
import os, sys, json, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
EXPECTED_ROOT = Path("D:/BooksVM").resolve()
if ROOT != EXPECTED_ROOT:
    print(f"ABORT: root {ROOT} != {EXPECTED_ROOT}", file=sys.stderr); sys.exit(1)
BASE_URL = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")

QUERIES = ["The Rivalry", "Hunger", "Atomic", "Dune", "zzzz"]
EXPECTED_NOT_ON_MAP = "Not on this map: it covers popular books only"

def ej(page, expr):
    return page.evaluate(expr)

def run():
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1600, "height": 900}, device_scale_factor=1)
        page = context.new_page()
        page.set_default_timeout(30000)
        page.goto(BASE_URL, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(300)

        q = page.locator("input#q")
        for query in QUERIES:
            print(f"\n{'='*70}\nG1 SEARCH: {query!r}\n{'='*70}", flush=True)
            q.click()
            page.wait_for_timeout(200)
            # type char by char (real input events)
            for ch in query:
                q.type(ch, delay=20)
                page.wait_for_timeout(60)
            page.wait_for_timeout(1000)
            html = ej(page, "document.getElementById('sideContent').innerHTML")
            print(f"  sideContent length: {len(html) if html else 0}", flush=True)
            if EXPECTED_NOT_ON_MAP in html:
                print(f"  RESULT: {EXPECTED_NOT_ON_MAP}")
                continue
            # Parse rows
            rows = ej(page, '''(()=>{
              const wrap = document.getElementById('searchWrap');
              if(!wrap) return null;
              return Array.from(wrap.querySelectorAll('.list-row')).map(btn=>{
                const dot = btn.querySelector('.list-dot');
                const title = btn.querySelector('.list-title');
                const author = btn.querySelector('.list-author');
                const rank = btn.querySelector('.list-rank');
                return {rank: rank?rank.textContent:'', title: title?title.textContent:'', author: author?author.textContent:'',
                        dotBg: dot?getComputedStyle(dot).backgroundColor:'', dotW: dot?dot.offsetWidth:0, dotH: dot?dot.offsetHeight:0};
              });
            })()''')
            if not rows:
                print("  FAIL: no searchWrap/rows"); failures.append(query); continue
            print(f"  N results shown: {len(rows)}", flush=True)
            all_good = True
            for r in rows:
                t = r['title']; a = r['author']
                empty = (not t) or (not a)
                dash = (t == "—") or (a == "—") or ("—" in t) or ("—" in a)
                dot_ok = (r['dotW'] >= 10 and r['dotH'] >= 10)
                status = "OK" if (not empty and not dash and dot_ok) else "FAIL"
                if status == "FAIL": all_good = False; failures.append(f"{query}: row rank={r['rank']}")
                print(f"    rank={r['rank']} title={t!r} author={a!r} dot={r['dotBg']} {r['dotW']}x{r['dotH']} [{status}]", flush=True)
            if not all_good: failures.append(query)
            # Enter selects first result
            try:
                page.keyboard.press("Enter")
                page.wait_for_timeout(400)
                sel = ej(page, "state.sel")
                print(f"  After Enter: state.sel={sel}", flush=True)
            except Exception as e:
                print(f"  Enter error: {e}", flush=True); failures.append(query+" Enter")
            # Escape clears search
            try:
                q.type("x", delay=10)
                page.wait_for_timeout(200)
                page.keyboard.press("Escape")
                page.wait_for_timeout(200)
                term = ej(page, "state.term")
                html2 = ej(page, "document.getElementById('sideContent').innerHTML")
                print(f"  After Escape: state.term={term!r} side empty={not html2 or len(html2)==0}", flush=True)
                if term != "" or (html2 and len(html2) > 0):
                    failures.append(query+" Escape"); print("  Escape: FAIL search not cleared", flush=True)
            except Exception as e:
                print(f"  Escape error: {e}", flush=True); failures.append(query+" Escape")

        browser.close()
    print(f"\nG1 RESULT: {'PASS' if not failures else 'FAIL'} ({len(failures)} issues)", flush=True)
    return 0 if not failures else 1

if __name__ == "__main__":
    sys.exit(run())
