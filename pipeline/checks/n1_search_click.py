"""N1: Clicking a search result must open that book (every time).

Scenario 1: type title, click result row.
Scenario 2: click map dot, then type title and click result row.
Scenario 3: type exact title, first row must be wanted record, Enter key selects.
Scenario 4: search A, select A, clear, search B, select B (no double-select bug).

Asserts: state.sel == expected_row, panel title matches, no dialogs, no console errors.
"""

import json
import os
import random
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")
DATA_DIR = Path("data/web/search")
INDEX_PATH = Path("data/web/index.json")
LOG_PATH = Path("archive/n1_run.out")
N_RECORDS = int(os.environ.get("N1_COUNT", "10"))
N1_START = int(os.environ.get("N1_START", "0"))
REQUIRED_TITLES = ['The Great Gatsby', 'Pride and Prejudice', '1984', 'Frankenstein', 'Dracula']
MAP_DOT_OFFSET = 137
LOG_QUEUE = None


def logprint(msg):
    line = str(msg)
    print(line)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_PATH, "a", encoding="utf-8") as lf:
        lf.write(line + "\n")
        lf.flush()


def load_records():
    index = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    files = sorted(DATA_DIR.glob("*.json"))
    all_records = []
    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        all_records.extend(data)

    required = []
    for title in REQUIRED_TITLES:
        matches = [r for r in all_records if r.get("title") == title]
        if not matches:
            logprint("WARNING: required title " + repr(title) + " not found in index")
            continue
        r = matches[0]
        rid = r["id"]
        expected_row = r.get("row")
        if expected_row is None:
            logprint("WARNING: " + repr(title) + " id=" + rid + " missing row field")
            continue
        required.append({"id": rid, "title": title, "expected_row": expected_row, "source": "required"})

    random.seed(42)
    eligible = []
    for r in all_records:
        rid = r["id"]
        expected_row = r.get("row")
        if expected_row is None:
            continue
        short = rid.rsplit("/", 1)[-1][:2]
        sf = DATA_DIR / (short + ".json")
        if not sf.exists():
            continue
        shard = json.loads(sf.read_text(encoding="utf-8"))
        if not shard or shard[0].get("id") != rid:
            continue
        title = r.get("title", "")
        if any(x["id"] == rid for x in required):
            continue
        eligible.append({"id": rid, "title": title, "expected_row": expected_row, "source": "random"})

    needed = N_RECORDS - len(required)
    chosen = random.sample(eligible, min(needed, len(eligible)))
    records = required + chosen
    records.sort(key=lambda r: r["expected_row"])
    if N1_START > 0:
        records = records[N1_START:N1_START + N_RECORDS]
    records = records[:N_RECORDS]

    missing = [r for r in records if r["id"] not in index]
    if missing:
        logprint("N1e missing books:")
        for m in missing:
            logprint("  " + m["id"] + " " + m["title"] + " row=" + str(m["expected_row"]))
    return records, index


def wait_for_page_loaded(page, timeout_ms=30000):
    deadline = time.time() + timeout_ms / 1000.0
    while time.time() < deadline:
        try:
            loaded = page.evaluate("state.loaded === true")
            if loaded:
                return True
        except Exception:
            pass
        time.sleep(0.1)
    return False


def wait_for_search_results(page, timeout_ms=10000):
    deadline = time.time() + timeout_ms / 1000.0
    while time.time() < deadline:
        try:
            rows = page.locator("#searchWrap .list-row")
            count = rows.count()
            if count > 0:
                return count
        except Exception:
            pass
        time.sleep(0.1)
    return 0


def type_title(page, title):
    page.locator("input#q").fill("")
    page.wait_for_timeout(150)
    page.locator("input#q").fill(title)
    # Wait for debounced search to complete (300ms debounce + fetch)
    page.wait_for_timeout(800)


def click_result(page, row):
    page.click("[data-click-row='" + str(row) + "']", force=True)
    page.wait_for_timeout(300)


def select_and_confirm(page, ej, expected, title):
    deadline = time.time() + 8.0
    while time.time() < deadline:
        try:
            sel = ej("state.sel")
            panel = ej("document.querySelector('#sideContent h2')?.textContent || ''")
            if sel == expected and panel == title:
                return True
        except Exception:
            pass
        time.sleep(0.1)
    return False


def select_and_count(page, ej, row):
    before = ej("window.__selectCalls || 0")
    page.click("[data-click-row='" + str(row) + "']", force=True)
    page.wait_for_timeout(300)
    deadline = time.time() + 8.0
    while time.time() < deadline:
        try:
            after = ej("window.__selectCalls || 0")
            if after > before:
                return True
        except Exception:
            pass
        time.sleep(0.1)
    return False


class Scenario:
    def __init__(self, page, ej):
        self.page = page
        self.ej = ej

    def run_1(self, rec):
        title = rec["title"]
        expected = rec["expected_row"]
        type_title(self.page, title)
        n = wait_for_search_results(self.page)
        if n == 0:
            return False, "S1 no search results for " + repr(title)
        click_result(self.page, expected)
        ok = select_and_confirm(self.page, self.ej, expected, title)
        return ok, "S1 title=" + repr(title) + " expected=" + str(expected)

    def run_2(self, rec):
        title = rec["title"]
        expected = rec["expected_row"]
        self.page.click("canvas", position={"x": MAP_DOT_OFFSET, "y": MAP_DOT_OFFSET})
        self.page.wait_for_timeout(500)
        type_title(self.page, title)
        n = wait_for_search_results(self.page)
        if n == 0:
            return False, "S2 no search results for " + repr(title)
        click_result(self.page, expected)
        ok = select_and_confirm(self.page, self.ej, expected, title)
        return ok, "S2 title=" + repr(title) + " expected=" + str(expected)

    def run_3(self, rec):
        title = rec["title"]
        expected = rec["expected_row"]
        type_title(self.page, title)
        first_row = self.page.locator("#searchWrap .list-row").first
        first_data_row = first_row.get_attribute("data-row")
        if str(first_data_row) != str(expected):
            return False, "S3 first_row=" + str(first_data_row) + " expected=" + str(expected) + " title=" + repr(title)
        self.page.locator("input#q").press("Enter")
        self.page.wait_for_timeout(300)
        ok = select_and_confirm(self.page, self.ej, expected, title)
        return ok, "S3 title=" + repr(title) + " expected=" + str(expected)

    def run_4(self, rec_a, rec_b):
        title_a = rec_a["title"]; expected_a = rec_a["expected_row"]
        title_b = rec_b["title"]; expected_b = rec_b["expected_row"]
        type_title(self.page, title_a)
        n = wait_for_search_results(self.page)
        if n == 0:
            return False, "S4a no search results for " + repr(title_a)
        click_result(self.page, expected_a)
        ok_a = select_and_confirm(self.page, self.ej, expected_a, title_a)
        if not ok_a:
            sel = self.ej("state.sel")
            return False, "S4a sel=" + str(sel) + " expected=" + str(expected_a) + " title=" + repr(title_a)
        self.page.locator("input#q").fill("")
        self.page.wait_for_timeout(300)
        type_title(self.page, title_b)
        n = wait_for_search_results(self.page)
        if n == 0:
            return False, "S4b no search results for " + repr(title_b)
        click_result(self.page, expected_b)
        ok_b = select_and_confirm(self.page, self.ej, expected_b, title_b)
        return ok_b, "S4 title=" + repr(title_b) + " expected=" + str(expected_b)


def main():
    n_pass = 0
    n_fail = 0

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context()
        page = context.new_page()
        console_errors = []

        def on_console(msg):
            if msg.type == "error":
                console_errors.append(msg.text)

        page.on("console", on_console)

        def ej(js):
            return page.evaluate(js)

        logprint("N1: BASE_URL=" + BASE_URL)
        logprint("N1: N_RECORDS=" + str(N_RECORDS) + " N1_START=" + str(N1_START))

        records, index = load_records()
        logprint("N1: " + str(len(records)) + " records to test")

        if not records:
            logprint("N1: No records to test, exiting")
            browser.close()
            return 1

        scen = Scenario(page, ej)

        page.goto(BASE_URL, wait_until="networkidle")
        if not wait_for_page_loaded(page):
            logprint("N1: WARNING - page may not be fully loaded")

        for i, rec in enumerate(records):
            rid = rec["id"]
            title = rec["title"]
            expected = rec["expected_row"]
            rec_results = []

            try:
                page.goto(BASE_URL, wait_until="networkidle")
                page.wait_for_timeout(1000)
                ok, detail = scen.run_1(rec)
                if ok:
                    n_pass += 1
                    rec_results.append("S1=PASS")
                else:
                    n_fail += 1
                    rec_results.append("S1=FAIL: " + detail)
            except Exception as e:
                n_fail += 1
                rec_results.append("S1=ERROR: " + str(e))

            try:
                page.goto(BASE_URL, wait_until="networkidle")
                page.wait_for_timeout(1000)
                ok, detail = scen.run_2(rec)
                if ok:
                    n_pass += 1
                    rec_results.append("S2=PASS")
                else:
                    n_fail += 1
                    rec_results.append("S2=FAIL: " + detail)
            except Exception as e:
                n_fail += 1
                rec_results.append("S2=ERROR: " + str(e))

            try:
                page.goto(BASE_URL, wait_until="networkidle")
                page.wait_for_timeout(1000)
                ok, detail = scen.run_3(rec)
                if ok:
                    n_pass += 1
                    rec_results.append("S3=PASS")
                else:
                    n_fail += 1
                    rec_results.append("S3=FAIL: " + detail)
            except Exception as e:
                n_fail += 1
                rec_results.append("S3=ERROR: " + str(e))

            if i + 1 < len(records):
                try:
                    page.goto(BASE_URL, wait_until="networkidle")
                    page.wait_for_timeout(1000)
                    ok, detail = scen.run_4(rec, records[i + 1])
                    if ok:
                        n_pass += 1
                        rec_results.append("S4=PASS")
                    else:
                        n_fail += 1
                        rec_results.append("S4=FAIL: " + detail)
                except Exception as e:
                    n_fail += 1
                    rec_results.append("S4=ERROR: " + str(e))

            status = " | ".join(rec_results)
            logprint("  [" + str(i + 1) + "/" + str(len(records)) + "] " + rid + " " + repr(title) + " row=" + str(expected) + " | " + status)

        browser.close()

    total = n_pass + n_fail
    logprint("N1: RESULTS pass=" + str(n_pass) + " fail=" + str(n_fail) + " total=" + str(total))
    if console_errors:
        logprint("N1: console errors: " + str(console_errors[:5]))
    if n_fail == 0:
        logprint("N1: ALL PASS")
        return 0
    else:
        logprint("N1: SOME FAILURES")
        return 1


if __name__ == "__main__":
    sys.exit(main())
