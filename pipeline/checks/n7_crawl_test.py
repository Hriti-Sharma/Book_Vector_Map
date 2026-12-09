"""N7: Crawl the page and assert every request returns 200.
Also checks og.png and apple-touch-icon exist, and that data is fetched with
?v=<content_hash>.
"""
from __future__ import annotations
import os, sys
from collections import Counter
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")

def run_one():
    print(f"\n{'='*70}\nN7 REQUEST CRAWL: {BASE_URL}\n{'='*70}", flush=True)
    failures = []
    def check(test, ok, measured="", detail=""):
        status = "PASS" if ok else "FAIL"
        print(f"  [{status:4s}] {test:30s} {measured}", flush=True)
        if detail: print(f"         {detail}", flush=True)
        if not ok: failures.append(f"{test}: {detail} [{measured}]")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1600, "height": 900}, color_scheme="light")
        page = context.new_page()
        page.set_default_timeout(15000)
        page.on("pageerror", lambda e: print(f"  PAGEERROR: {e}", flush=True))
        responses = []
        page.on("response", lambda r: responses.append((r.url, r.status, r.request.method)))
        page.goto(BASE_URL, wait_until="load", timeout=15000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        # let all in-flight data fetches finish
        page.wait_for_timeout(3000)

        statuses = Counter(s for _, s, _ in responses)
        print(f"  total responses captured: {len(responses)}")
        non200 = [(u, s, m) for u, s, m in responses if s != 200]
        for u, s, m in non200:
            print(f"    NON-200: {m} {s} {u}")
            check(f"request_200_{m}", False, f"{s}", u)
        check("all_requests_200", len(non200) == 0, f"{len(responses)} requests, {len(non200)} non-200")

        # og.png and apple-touch-icon must exist (fetched explicitly)
        base = BASE_URL.rsplit("/", 1)[0]
        og_resp = page.goto(base + "/og.png", wait_until="load", timeout=15000)
        at_resp = page.goto(base + "/apple-touch-icon.png", wait_until="load", timeout=15000)
        check("og.png_exists_200", og_resp is not None and og_resp.status == 200, f"status={og_resp.status if og_resp else None}")
        check("apple-touch-icon_exists_200", at_resp is not None and at_resp.status == 200, f"status={at_resp.status if at_resp else None}")

        # data fetched with ?v=<content_hash>
        data_reqs = [r for r in responses if "/data/web/" in r[0] and "?" in r[0]]
        versioned = [r for r in data_reqs if "?v=" in r[0]]
        check("data_fetch_versioned", len(versioned) > 0, f"{len(data_reqs)} data requests, {len(versioned)} with ?v=")
        if versioned:
            print(f"  example versioned request: {versioned[0][0]}")

        print("\n  Full request log:")
        for u, s, m in responses:
            print(f"    {m} {s} {u}")

        browser.close()

    print(f"  Assertion failures: {len(failures)}", flush=True)
    for f in failures: print(f"    FAIL: {f}", flush=True)
    print(f"RESULT: {'PASS' if len(failures) == 0 else 'FAIL'}", flush=True)
    return len(failures) == 0

if __name__ == "__main__":
    run_one()
