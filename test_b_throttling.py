"""Test (b): Network throttling tests.
Profile A: 1.6 Mbps down, 150 ms latency -> target: map appears below 8 s
Profile B: 10 Mbps, 40 ms -> target: map appears below 3 s
Also: embeddings file blocked -> map must still appear.
"""
import os, sys, time
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8001/web/index.html")

def run(base_url):
    results = {}

    for profile_name, down_kbps, up_kbps, latency_ms, target_s in [
        ("A (1.6Mbps/150ms)", 1600, 1600, 150, 8),
        ("B (10Mbps/40ms)", 10000, 10000, 40, 3),
    ]:
        print(f"\nTEST B: Throttling {profile_name} - {base_url}", flush=True)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width":1600,"height":900})
            page = context.new_page()

            # Apply network throttling via CDP
            client = context.new_cdp_session(page)
            client.send("Network.emulateNetworkConditions", {
                "offline": False,
                "latency": latency_ms,
                "downloadThroughput": down_kbps * 1024 / 8,  # bytes/sec
                "uploadThroughput": up_kbps * 1024 / 8,
            })

            t0 = time.monotonic()
            page.goto(base_url, wait_until="load", timeout=60000)
            try:
                page.wait_for_function("window.__mapReady === true && window.__pointsVisible > 1000", timeout=60000)
                elapsed = time.monotonic() - t0
                print(f"  Map ready in {elapsed:.1f}s (target: <{target_s}s)", flush=True)
                ok = elapsed < target_s
            except Exception as e:
                elapsed = time.monotonic() - t0
                print(f"  Map NOT ready after {elapsed:.1f}s: {e}", flush=True)
                ok = False
            print(f"  RESULT: {'PASS' if ok else 'FAIL'}", flush=True)
            results[profile_name] = ok
            browser.close()

    # Test with embeddings blocked
    print(f"\nTEST B: Embeddings blocked - {base_url}", flush=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width":1600,"height":900})
        page = context.new_page()

        # Block embeddings_q8.bin
        page.route("**/embeddings_q8.bin", lambda route: route.abort())

        page.goto(base_url, wait_until="load", timeout=30000)
        try:
            page.wait_for_function("window.__mapReady === true && window.__pointsVisible > 1000", timeout=30000)
            pv = page.evaluate("window.__pointsVisible || -1")
            print(f"  Map ready with embeddings blocked: pointsVisible={pv}", flush=True)
            ok = pv > 1000
        except Exception as e:
            print(f"  Map NOT ready with embeddings blocked: {e}", flush=True)
            ok = False
        print(f"  RESULT: {'PASS' if ok else 'FAIL'}", flush=True)
        results["embeddings_blocked"] = ok
        browser.close()

    all_ok = all(results.values())
    print(f"\n  Overall: {'PASS' if all_ok else 'FAIL'}", flush=True)
    return all_ok

if __name__ == "__main__":
    ok = run(BASE_URL)
    sys.exit(0 if ok else 1)