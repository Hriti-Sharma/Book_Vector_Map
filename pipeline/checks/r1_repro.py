"""R1 Repro: Second search click ignored."""
import json
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = "http://localhost:8001/web/index.html"

PAIRS = [
    ("Harry Potter and the Philosopher's Stone", "/works/OL82563W", 4,
     "A Game of Thrones", "/works/OL257943W", 5),
    ("Animal Farm", "/works/OL1168007W", 9,
     "Think and Grow Rich", "/works/OL527464W", 10),
    ("Think and Grow Rich", "/works/OL527464W", 10,
     "The Hunger Games", "/works/OL5735363W", 11),
    ("Lord of the Flies", "/works/OL455327W", 28,
     "The Lightning Thief", "/works/OL492658W", 29),
    ("The Shining", "/works/OL81633W", 44,
     "Catching Fire", "/works/OL5735360W", 45),
]


def load_page(page):
    page.goto(BASE_URL, wait_until="networkidle")
    page.wait_for_timeout(1000)


def wait_for_sel(page, expected_row, timeout_ms=10000):
    deadline = time.time() + timeout_ms / 1000.0
    while time.time() < deadline:
        try:
            sel = page.evaluate("state.sel")
            if sel == expected_row:
                return True
        except Exception:
            pass
        time.sleep(0.05)
    return False


def type_title_slow(page, title, delay_ms=60):
    page.locator("input#q").press("Control+A")
    page.locator("input#q").press("Delete")
    page.wait_for_timeout(150)
    for ch in title:
        page.locator("input#q").press(ch)
        page.wait_for_timeout(delay_ms / 1000.0)
    page.wait_for_timeout(800)


def wait_for_search_rows(page, timeout_ms=10000):
    deadline = time.time() + timeout_ms / 1000.0
    while time.time() < deadline:
        try:
            count = page.locator("#searchWrap .list-row").count()
            if count > 0:
                return count
        except Exception:
            pass
        time.sleep(0.05)
    return 0


def click_result_by_id(page, rec_id):
    rows = page.locator("#searchWrap .list-row")
    count = rows.count()
    for i in range(count):
        row = rows.nth(i)
        data_id = row.get_attribute("data-id")
        if data_id == rec_id:
            box = row.bounding_box()
            if box:
                cx = box["x"] + box["width"] / 2
                cy = box["y"] + box["height"] / 2
                page.mouse.click(cx, cy)
                page.wait_for_timeout(300)
                return True, box
    return False, None


def add_event_listeners(page):
    page.evaluate("""
        window.__r1_events = [];
        document.addEventListener('pointerdown', function(e) {
            if (e.target.closest && e.target.closest('.list-row')) {
                window.__r1_events.push({type: 'pointerdown', row: e.target.closest('.list-row').getAttribute('data-click-row'), x: e.clientX, y: e.clientY});
            }
        }, true);
        document.addEventListener('click', function(e) {
            if (e.target.closest && e.target.closest('.list-row')) {
                window.__r1_events.push({type: 'click', row: e.target.closest('.list-row').getAttribute('data-click-row'), x: e.clientX, y: e.clientY});
            }
        }, true);
    """)


def get_click_target(page, cx, cy):
    return page.evaluate("""
        (pt) => {
            const el = document.elementFromPoint(pt.x, pt.y);
            if (!el) return null;
            const row = el.closest('.list-row');
            return {tag: el.tagName, class: el.className, id: el.id,
                    dataRow: row ? row.getAttribute('data-row') : null,
                    dataId: row ? row.getAttribute('data-id') : null,
                    dataClickRow: row ? row.getAttribute('data-click-row') : null};
        }
    """, {"x": cx, "y": cy})


def log_state(page, label):
    data = page.evaluate("""
        () => {
            const sel = state.sel;
            const term = state.term || '';
            const wrap = document.getElementById('searchWrap');
            let rows = [];
            if (wrap) {
                const rowEls = wrap.querySelectorAll('.list-row');
                for (let i = 0; i < rowEls.length; i++) {
                    rows.push(rowEls[i].getAttribute('data-id'));
                }
            }
            const panel = document.querySelector('#sideContent h2');
            const panelTitle = panel ? panel.textContent : '';
            return {sel: sel, term: term, hasWrap: wrap !== null, rowCount: rows.length, rowIds: rows, panelTitle: panelTitle};
        }
    """)
    print('  [' + label + '] sel=' + str(data['sel']) + ' term=' + repr(data['term']) + ' hasWrap=' + str(data['hasWrap']) + ' rows=' + str(data['rowCount']) + ' rowIds=' + str(data['rowIds']) + ' panelTitle=' + repr(data['panelTitle']))
    return data


def run_pair(page, title_a, id_a, row_a, title_b, id_b, row_b, pair_num):
    print("\n=== Pair " + str(pair_num) + ": " + repr(title_a) + " (row " + str(row_a) + ") -> " + repr(title_b) + " (row " + str(row_b) + ") ===")

    load_page(page)

    print("  Typing book A:", repr(title_a))
    type_title_slow(page, title_a)
    n = wait_for_search_rows(page)
    if n == 0:
        print("  FAIL: No search results for A")
        return False

    print("  Clicking A's result row")
    add_event_listeners(page)
    ok, box = click_result_by_id(page, id_a)
    if not ok:
        print("  FAIL: Could not click A's result")
        return False

    if box:
        cx = box["x"] + box["width"] / 2
        cy = box["y"] + box["height"] / 2
        target = get_click_target(page, cx, cy)
        print("  Click target at A's row center:", target)

    if not wait_for_sel(page, row_a):
        print("  FAIL: state.sel never reached " + str(row_a) + " after clicking A")
        return False
    print("  OK: state.sel == " + str(row_a) + " after selecting A")

    print("  Clearing search box with Control+A, Delete")
    page.locator("input#q").press("Control+A")
    page.locator("input#q").press("Delete")
    page.wait_for_timeout(300)

    print("  Typing book B at 60ms/key:", repr(title_b))
    type_title_slow(page, title_b, delay_ms=60)

    n = wait_for_search_rows(page)
    if n == 0:
        print("  FAIL: No search results for B")
        return False

    print("  Clicking B's result row")
    ok, box = click_result_by_id(page, id_b)
    if not ok:
        print("  FAIL: Could not click B's result")
        return False

    if box:
        cx = box["x"] + box["width"] / 2
        cy = box["y"] + box["height"] / 2
        target = get_click_target(page, cx, cy)
        print("  Click target at B's row center:", target)

    print("  Logging state every 50ms for 3s after clicking B...")
    deadline = time.time() + 3.0
    while time.time() < deadline:
        log_state(page, "t=" + str(round(time.time(), 1)) + "s")
        time.sleep(0.05)

    events = page.evaluate("window.__r1_events || []")
    print("  Captured events: " + str(len(events)))
    for ev in events:
        print("    " + ev['type'] + " row=" + str(ev['row']) + " at (" + str(ev['x']) + "," + str(ev['y']) + ")")

    final = page.evaluate("state.sel")
    panel = page.evaluate("document.querySelector('#sideContent h2')?.textContent || ''")
    print("\n  FINAL: state.sel=" + str(final) + " expected=" + str(row_b) + " panel=" + repr(panel))
    if final == row_b and panel == title_b:
        print("  PASS: Second book selected correctly")
        return True
    else:
        print("  FAIL: Second book NOT selected correctly")
        return False


def main():
    n_pass = 0
    n_fail = 0

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context()
        page = context.new_page()

        console_msgs = []
        def on_console(msg):
            console_msgs.append(msg.text)

        page.on("console", on_console)

        for i, (title_a, id_a, row_a, title_b, id_b, row_b) in enumerate(PAIRS):
            try:
                ok = run_pair(page, title_a, id_a, row_a, title_b, id_b, row_b, i + 1)
                if ok:
                    n_pass += 1
                else:
                    n_fail += 1
            except Exception as e:
                print("  ERROR: " + str(e))
                n_fail += 1

        browser.close()

    total = n_pass + n_fail
    print("\nR1 RESULTS: pass=" + str(n_pass) + " fail=" + str(n_fail) + " total=" + str(total))
    if console_msgs:
        print("\nCONSOLE MESSAGES:")
        for m in console_msgs[-30:]:
            print("  " + m)
    if n_fail == 0:
        print("R1: ALL PASS")
        return 0
    else:
        print("R1: SOME FAILURES")
        return 1


if __name__ == "__main__":
    sys.exit(main())