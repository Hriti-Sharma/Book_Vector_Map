"""M1: Test required titles - verify each opens correctly."""
from __future__ import annotations
import os, sys, json
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")
REQUIRED = ["The fire sermon", "The Rivalry", "Dune", "Hunger Games",
            "Atomic Habits", "Become what you are"]

def run():
    print("M1 REQUIRED TITLES TEST")
    with open('data/web/index.json', encoding='utf-8') as f:
        index_map = json.load(f)
    title_to_olid = {}
    for sf in sorted(Path('data/web/shards').glob('*.json')):
        with open(sf, encoding='utf-8') as f:
            for b in json.load(f):
                title_to_olid[b.get('title','')] = b.get('id','')
        if len(title_to_olid) > 40000: break

    mismatches = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width":1600,"height":900}, device_scale_factor=1)
        page = context.new_page()
        page.goto(BASE_URL, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(500)
        ej = page.evaluate
        ej("""(()=>{const e=document.getElementById('err');if(e)e.style.display='none';})()""")

        def reset():
            ej("""(()=>{
                document.getElementById('q').value=''; state.term='';
                document.getElementById('sideContent').innerHTML='';
                window.__searchMarkers=[];
                const c=document.getElementById('searchCount');if(c)c.textContent='';
                rebuildVisible();
            })()""")
            page.wait_for_timeout(300)

        def type_wait(text, post_ms=800):
            el = page.locator("input#q")
            el.click(force=True); el.fill("")
            page.wait_for_timeout(200)
            for ch in text:
                el.type(ch, delay=0); page.wait_for_timeout(120)
            page.wait_for_timeout(post_ms)

        def click_by_text(title_text):
            r = ej("""(t)=>{
                const w=document.getElementById('searchWrap');
                if(!w) return null;
                for (const b of Array.from(w.querySelectorAll('.list-row'))) {
                    const tt=b.querySelector('.list-title')?.textContent||'';
                    if (tt===t) return {row:b.getAttribute('data-click-row'),id:b.getAttribute('data-id')};
                }
                return null;
            }""", title_text)
            if not r: return None
            page.click(f"[data-click-row='{r['row']}']", force=True)
            page.wait_for_timeout(800)
            return r

        def panel_title(): return ej("document.querySelector('#sideContent h2')?.textContent||''")
        def state_sel(): return ej("state.sel")

        for i, title_text in enumerate(REQUIRED):
            olid = title_to_olid.get(title_text)
            true_row = index_map.get(olid) if olid else None
            reset()
            type_wait(title_text)
            info = click_by_text(title_text)
            if not info:
                print(f"  [{i}] FAIL: no row for '{title_text}'")
                mismatches.append(f"NO ROW: '{title_text}'")
                continue
            pt = panel_title(); sel = state_sel()
            ok = (pt == title_text and sel == true_row)
            print(f"  [{i}] {'PASS' if ok else 'FAIL'}: '{title_text}' -> panel='{pt}' sel={sel} expected_row={true_row} clicked_row={info['row']}")
            if not ok:
                mismatches.append(f"CLICK: '{title_text}' -> panel='{pt}' sel={sel} expected={true_row}")

        print(f"\nM1 REQUIRED: {len(mismatches)} mismatches out of {len(REQUIRED)}")
        for m in mismatches: print(f"  {m}")
        browser.close()
    return len(mismatches)

if __name__ == "__main__":
    n = run()
    sys.exit(1 if n > 0 else 0)