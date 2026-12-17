"""O1: Search must find titles with non-letter or space prefixes."""

import json
import os
import random
import sys
import time
import unicodedata
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")
DATA_DIR = Path("data/web/search")
INDEX_PATH = Path("data/web/index.json")
LOG_PATH = Path("archive/o1_run.out")
O1_COUNT = int(os.environ.get("O1_COUNT", "100"))
O1_START = int(os.environ.get("O1_START", "0"))

def logprint(msg):
    line = str(msg)
    print(line.encode("ascii", errors="replace").decode("ascii"))
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_PATH, "a", encoding="utf-8") as lf:
        lf.write(line + "\n")
        lf.flush()
REQUIRED_TITLES = ["The fire sermon", "The Rivalry", "Dune (Frank Herbert)", "Atomic Habits", "Become what you are", "The Hunger Games", "A song of stone"]

def normalize_key(text):
    if not text:
        return "__"
    s = str(text).lower().strip()
    for article in ("the ", "a ", "an "):
        if s.startswith(article):
            s = s[len(article):]
            break
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if ord(c) < 128)
    s = "".join(c for c in s if c.isalnum())
    if not s:
        return "__"
    key = s[:2]
    if len(key) < 2:
        key = key + "_" * (2 - len(key))

def load_records():
    index = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    all_entries = []
    for f in DATA_DIR.glob("*.json"):
        data = json.loads(f.read_text(encoding="utf-8"))
        all_entries.extend(data)
    required = []
    for title in REQUIRED_TITLES:
        matches = [e for e in all_entries if e.get("title") == title]
        if not matches:
            logprint("WARNING: required title " + repr(title) + " not found")
            continue
        e = matches[0]
        rid = e["id"]
        expected_row = index.get(rid)
        if expected_row is None:
            logprint("WARNING: " + repr(title) + " id=" + rid + " missing from index.json")
            continue
        required.append({"id": rid, "title": title, "expected_row": expected_row, "source": "required"})
    digit_latin = []
    for e in all_entries:
        title = e.get("title", "")
        if not title:
            continue
        first = title[0]
        is_digit = first.isdigit()
        is_non_latin = False
        try:
            name = unicodedata.name(first)
            if "LATIN" not in name and "DIGIT" not in name:
                is_non_latin = True
        except ValueError:
            is_non_latin = True
        if (is_digit or is_non_latin) and not any(x["id"] == e["id"] for x in required):
            rid = e["id"]
            expected_row = index.get(rid)
            if expected_row is not None:
                digit_latin.append({"id": rid, "title": title, "expected_row": expected_row, "source": "digit_latin"})
    random.seed(12345)
    chosen_dl = random.sample(digit_latin, min(10, len(digit_latin)))
    records = required + chosen_dl
    eligible = []
    for e in all_entries:
        rid = e["id"]
        expected_row = index.get(rid)
        if expected_row is None:
            continue
        if any(x["id"] == rid for x in records):
            continue
        eligible.append({"id": rid, "title": e.get("title", ""), "expected_row": expected_row, "source": "random"})
    records = records + eligible
    records.sort(key=lambda r: r["expected_row"])
    if O1_START > 0:
        records = records[O1_START:O1_START + O1_COUNT]
    else:
        records = records[:O1_COUNT]
    records = records[:O1_COUNT]
    return records, index


def wait_for_page_loaded(page, timeout_ms=30000):
    deadline = time.time() + timeout_ms / 1000.0
    while time.time() < deadline:
        try:
            if page.evaluate("state.loaded === true"):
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
            if rows.count() > 0:
                return rows.count()
        except Exception:
            pass
        time.sleep(0.1)
    return 0

def type_title_char_by_char(page, title):
    page.locator("input#q").fill("")
    page.wait_for_timeout(150)
    page.locator("input#q").fill(title)
    page.wait_for_timeout(800)

def find_row_by_id(page, rec_id):
    rows = page.locator("#searchWrap .list-row")
    count = rows.count()
    for i in range(count):
        row = rows.nth(i)
        data_id = row.get_attribute("data-id")
        if data_id == rec_id:
            return i, row
    return None, None

def click_row(page, row):
    row.click(force=True)
    page.wait_for_timeout(300)

def select_and_confirm(page, ej, expected_row, title):
    deadline = time.time() + 8.0
    while time.time() < deadline:
        try:
            sel = ej("state.sel")
            panel = ej("document.querySelector('#sideContent h2')?.textContent || ''")
            if sel == expected_row and panel == title:
                return True
        except Exception:
            pass
        time.sleep(0.1)
    return False

def check_no_dialogs(page):
    try:
        err = page.locator("#err")
        if err.is_visible():
            return False
    except Exception:
        pass
    return True

class Scenario:
    def __init__(self, page, ej):
        self.page = page
        self.ej = ej

    def run_s1(self, rec):
        title = rec["title"]
        expected = rec["expected_row"]
        rid = rec["id"]
        type_title_char_by_char(self.page, title)
        n = wait_for_search_results(self.page)
        if n == 0:
            return False, "S1 no search results for " + repr(title)
        idx, row = find_row_by_id(self.page, rid)
        if idx is None:
            return False, "S1 no row with data-id=" + rid + " for " + repr(title)
        click_row(self.page, row)
        ok = select_and_confirm(self.page, self.ej, expected, title)
        if not ok:
            sel = self.ej("state.sel")
            panel = self.ej("document.querySelector('#sideContent h2')?.textContent || ''")
            return False, "S1 sel=" + str(sel) + " expected=" + str(expected) + " panel=" + repr(panel) + " title=" + repr(title)
        if not check_no_dialogs(self.page):
            return False, "S1 dialog visible for " + repr(title)
        return True, "S1 title=" + repr(title) + " expected=" + str(expected)

    def run_s2(self, rec):
        title = rec["title"]
        expected = rec["expected_row"]
        rid = rec["id"]
        type_title_char_by_char(self.page, title)
        n = wait_for_search_results(self.page)
        if n == 0:
            return False, "S2 no search results for " + repr(title)
        idx, row = find_row_by_id(self.page, rid)
        if idx is None:
            return False, "S2 no row with data-id=" + rid + " for " + repr(title)
        click_row(self.page, row)
        self.page.wait_for_timeout(300)
        ok = select_and_confirm(self.page, self.ej, expected, title)
        if not ok:
            sel = self.ej("state.sel")
            panel = self.ej("document.querySelector('#sideContent h2')?.textContent || ''")
            return False, "S2 sel=" + str(sel) + " expected=" + str(expected) + " panel=" + repr(panel) + " title=" + repr(title)
        if not check_no_dialogs(self.page):
            return False, "S2 dialog visible for " + repr(title)
        return True, "S2 title=" + repr(title) + " expected=" + str(expected)

    def run_s3(self, rec_a, rec_b):
        title_a = rec_a["title"]; expected_a = rec_a["expected_row"]
        title_b = rec_b["title"]; expected_b = rec_b["expected_row"]
        type_title_char_by_char(self.page, title_a)
        n = wait_for_search_results(self.page)
        if n == 0:
            return False, "S3a no search results for " + repr(title_a)
        idx, row = find_row_by_id(self.page, rec_a["id"])
        if idx is None:
            return False, "S3a no row with data-id=" + rec_a["id"]
        click_row(self.page, row)
        ok = select_and_confirm(self.page, self.ej, expected_a, title_a)
        if not ok:
            return False, "S3a failed to select " + repr(title_a)
        type_title_char_by_char(self.page, title_b)
        self.page.wait_for_timeout(500)
        n = wait_for_search_results(self.page)
        if n == 0:
            return False, "S3b no search results for " + repr(title_b)
        idx, row = find_row_by_id(self.page, rec_b["id"])
        if idx is None:
            return False, "S3b no row with data-id=" + rec_b["id"]
        click_row(self.page, row)
        ok = select_and_confirm(self.page, self.ej, expected_b, title_b)
        if not ok:
            sel = self.ej("state.sel")
            panel = self.ej("document.querySelector('#sideContent h2')?.textContent || ''")
            return False, "S3b sel=" + str(sel) + " expected=" + str(expected_b) + " panel=" + repr(panel) + " title=" + repr(title_b)
        if not check_no_dialogs(self.page):
            return False, "S3 dialog visible for " + repr(title_b)
        return True, "S3 " + repr(title_a) + "->" + repr(title_b) + " expected=" + str(expected_b)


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
        logprint("O1: BASE_URL=" + BASE_URL)
        logprint("O1: O1_COUNT=" + str(O1_COUNT) + " O1_START=" + str(O1_START))
        records, index = load_records()
        logprint("O1: " + str(len(records)) + " records to test")
        if not records:
            logprint("O1: No records to test, exiting")
            browser.close()
            return 1
        scen = Scenario(page, ej)
        page.goto(BASE_URL, wait_until="networkidle")
        if not wait_for_page_loaded(page):
            logprint("O1: WARNING - page may not be fully loaded")
        for i, rec in enumerate(records):
            rid = rec["id"]
            title = rec["title"]
            expected = rec["expected_row"]
            rec_results = []
            try:
                page.goto(BASE_URL, wait_until="networkidle")
                page.wait_for_timeout(1000)
                ok, detail = scen.run_s1(rec)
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
                ok, detail = scen.run_s2(rec)
                if ok:
                    n_pass += 1
                    rec_results.append("S2=PASS")
                else:
                    n_fail += 1
                    rec_results.append("S2=FAIL: " + detail)
            except Exception as e:
                n_fail += 1
                rec_results.append("S2=ERROR: " + str(e))
            if i + 1 < len(records):
                try:
                    page.goto(BASE_URL, wait_until="networkidle")
                    page.wait_for_timeout(1000)
                    ok, detail = scen.run_s3(rec, records[i + 1])
                    if ok:
                        n_pass += 1
                        rec_results.append("S3=PASS")
                    else:
                        n_fail += 1
                        rec_results.append("S3=FAIL: " + detail)
                except Exception as e:
                    n_fail += 1
                    rec_results.append("S3=ERROR: " + str(e))
            status = " | ".join(rec_results)
            logprint("  [" + str(i + 1) + "/" + str(len(records)) + "] " + rid + " " + repr(title) + " row=" + str(expected) + " | " + status)
        browser.close()
    total = n_pass + n_fail
    logprint("O1: RESULTS pass=" + str(n_pass) + " fail=" + str(n_fail) + " total=" + str(total))
    if console_errors:
        logprint("O1: console errors: " + str(console_errors[:5]))
    if n_fail == 0:
        logprint("O1: ALL PASS")
        return 0
    else:
        logprint("O1: SOME FAILURES")
        return 1

if __name__ == "__main__":
    sys.exit(main())