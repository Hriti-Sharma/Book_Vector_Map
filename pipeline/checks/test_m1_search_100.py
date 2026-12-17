"""M1c: Test 100 titles - exact title match click, Enter, fast typing."""
from __future__ import annotations
import os, sys, json, random
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")

def load_data():
    titles = {}
    index_map = {}
    with open('data/web/index.json', encoding='utf-8') as f:
        index_map = json.load(f)
    shard_dir = Path('data/web/shards')
    for sf in sorted(shard_dir.glob('*.json'))[:3]:
        with open(sf, encoding='utf-8') as f:
            shard = json.load(f)
        for b in shard:
            titles[b.get('id','')] = b.get('title','')
    return titles, index_map

def run():
    print("="*70)
    print("M1c: 100 TITLE SEARCH TEST")
    print("="*70)
    required = ["The fire sermon", "The Rivalry", "Dune", "Hunger Games",
                "Atomic Habits", "Become what you are"]
    titles, index_map = load_data()
    test_titles = list(required)
    all_titles = [t for t in titles.values() if t]
    random.seed(42)
    random.shuffle(all_titles)
    for t in all_titles:
        if t not in test_titles:
            test_titles.append(t)
        if len(test_titles) >= 100:
            break
    print(f"Testing {len(test_titles)} titles")
    mismatches = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width":1600,"height":900}, device_scale_factor=1)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(f"PAGE ERROR: {e}"))
        page.on("console", lambda m: errors.append(f"CONSOLE {m.type}: {m.text[:200]}") if m.type=="error" else None)
        page.goto(BASE_URL, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(500)

        ej = page.evaluate
        ej("""(()=>{const err=document.getElementById('err');if(err)err.style.display='none';})()""")

        with open('data/web/index.json', encoding='utf-8') as f:
            index_map = json.load(f)
        title_to_olid = {}
        shard_dir = Path('data/web/shards')
        for sf in sorted(shard_dir.glob('*.json')):
            with open(sf, encoding='utf-8') as f:
                shard = json.load(f)
            for b in shard:
                title_to_olid[b.get('title','')] = b.get('id','')
            if len(title_to_olid) > 40000:
                break

        def type_and_wait(text, delay_ms=120, post_wait_ms=600):
            el = page.locator("input#q")
            el.click(force=True)
            el.fill("")
            page.wait_for_timeout(200)
            for ch in text:
                el.type(ch, delay=0)
                page.wait_for_timeout(delay_ms)
            page.wait_for_timeout(post_wait_ms / 1000)

        def click_row_by_text(title_text):
            result = ej("""(titleText)=>{
                const wrap = document.getElementById('searchWrap');
                if(!wrap) return {found:false};
                const rows = Array.from(wrap.querySelectorAll('.list-row'));
                for (const r of rows) {
                    const t = r.querySelector('.list-title')?.textContent || '';
                    if (t === titleText) {
                        return {found:true, row: r.getAttribute('data-click-row'), id: r.getAttribute('data-id'), text: t};
                    }
                }
                return {found:false, nrows: rows.length};
            }""", title_text)
            if not result['found']:
                return None
            page.click(f"[data-click-row='{result['row']}']", force=True)
            page.wait_for_timeout(800)
            return result

        def get_panel_title():
            return ej("document.querySelector('#sideContent h2')?.textContent || ''")

        def get_state_sel():
            return ej("state.sel")
        ej("""(()=>{const err=document.getElementById('err');if(err)err.style.display='none';})()""")

        with open('data/web/index.json', encoding='utf-8') as f:
            index_map = json.load(f)
        title_to_olid = {}
        shard_dir = Path('data/web/shards')
        for sf in sorted(shard_dir.glob('*.json')):
            with open(sf, encoding='utf-8') as f:
                shard = json.load(f)
            for b in shard:
                title_to_olid[b.get('title','')] = b.get('id','')
            if len(title_to_olid) > 40000:
                break

        def type_and_wait(text, delay_ms=120, post_wait_ms=600):
            el = page.locator("input#q")
            el.click(force=True)
            el.fill("")
            page.wait_for_timeout(200)
            for ch in text:
                el.type(ch, delay=0)
                page.wait_for_timeout(delay_ms)
            page.wait_for_timeout(post_wait_ms / 1000)

        def click_row_by_text(title_text):
            result = ej("""(titleText)=>{
                const wrap = document.getElementById('searchWrap');
                if(!wrap) return {found:false};
                const rows = Array.from(wrap.querySelectorAll('.list-row'));
                for (const r of rows) {
                    const t = r.querySelector('.list-title')?.textContent || '';
                    if (t === titleText) {
                        return {found:true, row: r.getAttribute('data-click-row'), id: r.getAttribute('data-id'), text: t};
                    }
                }
                return {found:false, nrows: rows.length};
            }""", title_text)
            if not result['found']:
                return None
            page.click(f"[data-click-row='{result['row']}']", force=True)
            page.wait_for_timeout(800)
            return result

        def get_panel_title():
            return ej("document.querySelector('#sideContent h2')?.textContent || ''")

        def get_state_sel():
            return ej("state.sel")
        print("\n--- Part 1: Exact title match click ({} titles) ---".format(len(test_titles)))
        for i, title_text in enumerate(test_titles):
            true_row = index_map.get(title_to_olid.get(title_text,''))
            if true_row is None:
                print(f"  [{i}] SKIP (no index row): {title_text}")
                continue
            # Reset: go back to map view (clear search)
            ej("""(()=>{
                document.getElementById('q').value='';
                state.term='';
                document.getElementById('sideContent').innerHTML='';
                window.__searchMarkers=[];
                const cnt=document.getElementById('searchCount');if(cnt)cnt.textContent='';
                rebuildVisible();
            })()""")
            page.wait_for_timeout(300)
            type_and_wait(title_text, 120, 800)
            info = click_row_by_text(title_text)
            if not info:
                mismatches.append(f"NO ROW: '{title_text}'")
                print(f"  [{i}] FAIL: no row for '{title_text}'")
                continue
            panel_title = get_panel_title()
            state_sel = get_state_sel()
            ok = (panel_title == title_text and state_sel == true_row)
            if not ok:
                mismatches.append(f"CLICK: '{title_text}' -> panel='{panel_title}' sel={state_sel} expected_row={true_row} clicked_row={info['row']}")
                print(f"  [{i}] FAIL: '{title_text}' -> panel='{panel_title}' sel={state_sel} (expected {true_row})")
            else:
                print(f"  [{i}] PASS: '{title_text}' -> panel='{panel_title}' sel={state_sel}")

        print("\n--- Part 2: Enter key (30 titles) ---")
        enter_titles = test_titles[:30]
        for i, title_text in enumerate(enter_titles):
            true_row = index_map.get(title_to_olid.get(title_text,''))
            if true_row is None:
                continue
            type_and_wait(title_text, 120, 600)
            page.locator("input#q").press("Enter")
            page.wait_for_timeout(800)
            panel_title = get_panel_title()
            state_sel = get_state_sel()
            ok = (panel_title == title_text and state_sel == true_row)
            if not ok:
                mismatches.append(f"ENTER: '{title_text}' -> panel='{panel_title}' sel={state_sel} expected_row={true_row}")
                print(f"  [{i}] FAIL: Enter '{title_text}' -> panel='{panel_title}' sel={state_sel} (expected {true_row})")
            else:
                print(f"  [{i}] PASS: Enter '{title_text}' -> panel='{panel_title}' sel={state_sel}")

        print("\n--- Part 3: Fast typing + immediate click (30 titles) ---")
        fast_titles = test_titles[30:60]
        for i, title_text in enumerate(fast_titles):
            true_row = index_map.get(title_to_olid.get(title_text,''))
            if true_row is None:
                continue
            type_and_wait(title_text, 30, 100)
            info = click_row_by_text(title_text)
            if not info:
                mismatches.append(f"FAST NO ROW: '{title_text}'")
                print(f"  [{i}] FAIL: no row for '{title_text}'")
                continue
            panel_title = get_panel_title()
            state_sel = get_state_sel()
            ok = (panel_title == title_text and state_sel == true_row)
            if not ok:
                mismatches.append(f"FAST: '{title_text}' -> panel='{panel_title}' sel={state_sel} expected_row={true_row} clicked_row={info['row']}")
                print(f"  [{i}] FAIL: Fast '{title_text}' -> panel='{panel_title}' sel={state_sel} (expected {true_row})")
            else:
                print(f"  [{i}] PASS: Fast '{title_text}' -> panel='{panel_title}' sel={state_sel}")

        print("\n" + "="*70)
        print(f"M1c RESULTS: {len(mismatches)} mismatches")
        print("="*70)
        for m in mismatches[:30]:
            print(f"  MISMATCH: {m}")
        if len(mismatches) > 30:
            print(f"  ... and {len(mismatches)-30} more")
        print("Errors:", errors[:5] if errors else "None")
        browser.close()

    return len(mismatches)

if __name__ == "__main__":
    n = run()
    sys.exit(1 if n > 0 else 0)