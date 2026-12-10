"""Test (a): Print every request made before the first drawn frame.
Target: no shard, no embeddings, no index.json, no model files before first frame;
total transferred before first frame below 1.5 MB.
"""
import os, sys, time, json
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8001/web/index.html")
FORBIDDEN_PREFIXES = ("shards/", "embeddings_q8", "index.json", "transformers", "cdn.jsdelivr")

def run(base_url):
    print(f"TEST A: Requests before first frame - {base_url}", flush=True)
    requests_before = []
    responses_before = {}
    frame_time = None

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width":1600,"height":900})
        page = context.new_page()

        def on_request(req):
            if frame_time is None:
                requests_before.append({
                    "url": req.url,
                    "method": req.method,
                    "time": time.monotonic()
                })

        def on_response(res):
            if frame_time is None and res.url not in responses_before:
                try:
                    body = res.body()
                    responses_before[res.url] = len(body)
                except Exception:
                    responses_before[res.url] = 0

        page.on("request", on_request)
        page.on("response", on_response)

        page.goto(base_url, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true", timeout=30000)
        frame_time = time.monotonic()
        page.wait_for_timeout(500)  # let any in-flight requests complete

        # Get total bytes from response sizes
        total_bytes = sum(responses_before.values())
        request_count = len(requests_before)

        print(f"\n  Requests before first frame: {request_count}", flush=True)
        print(f"  Total bytes before first frame: {total_bytes / 1048576:.2f} MB", flush=True)
        for r in requests_before:
            url = r["url"]
            size = responses_before.get(url, 0)
            flag = ""
            if any(url.endswith(fp) or fp in url for fp in FORBIDDEN_PREFIXES):
                flag = "  <-- FORBIDDEN"
            print(f"    {r['method']} {url} {size/1024:.1f} KB{flag}", flush=True)

        # Check for forbidden files
        forbidden = [r for r in requests_before if any(
            fp in r["url"] for fp in FORBIDDEN_PREFIXES)]
        no_forbidden = len(forbidden) == 0
        under_15mb = total_bytes < 1.5 * 1048576

        print(f"\n  No forbidden files before frame: {no_forbidden}", flush=True)
        print(f"  Total < 1.5 MB: {under_15mb} ({total_bytes/1048576:.2f} MB)", flush=True)
        ok = no_forbidden and under_15mb
        print(f"  RESULT: {'PASS' if ok else 'FAIL'}", flush=True)
        browser.close()
    return ok

if __name__ == "__main__":
    ok = run(BASE_URL)
    sys.exit(0 if ok else 1)