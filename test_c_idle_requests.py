"""Test (c): After first frame, 5 seconds idle - list of further requests must be empty.
"""
import os, sys, time
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8001/web/index.html")

def run(base_url):
    print(f"TEST C: Idle requests after first frame - {base_url}", flush=True)
    requests_after_frame = []
    frame_time = None

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width":1600,"height":900})
        page = context.new_page()

        def on_request(req):
            if frame_time is not None:
                requests_after_frame.append(req.url)

        page.on("request", on_request)

        page.goto(base_url, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true && window.__pointsVisible > 1000", timeout=30000)
        frame_time = time.monotonic()
        
        # Wait 5 seconds idle
        page.wait_for_timeout(5000)

        print(f"  Requests after first frame during 5s idle: {len(requests_after_frame)}", flush=True)
        for url in requests_after_frame:
            print(f"    {url}", flush=True)

        ok = len(requests_after_frame) == 0
        print(f"  RESULT: {'PASS' if ok else 'FAIL'}", flush=True)
        browser.close()
    return ok

if __name__ == "__main__":
    ok = run(BASE_URL)
    sys.exit(0 if ok else 1)