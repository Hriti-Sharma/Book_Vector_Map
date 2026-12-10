"""Test (g): Vibe search - download progress, results, overlap with Python.
"""
import os, sys, time, json
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8001/web/index.html")

QUERIES = [
    "cozy mystery set in a small village",
    "post-apocalyptic survival with a young hero",
    "slow-burn gothic romance",
    "books about habits and productivity",
    "funny picture books about friendship",
]

def run(base_url):
    print(f"TEST G: Vibe search - {base_url}", flush=True)
    all_ok = True
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width":1600,"height":900})
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        vibe_requests = []
        page.on("request", lambda req: vibe_requests.append(req.url) if "embeddings_q8" in req.url or "transformers" in req.url or "cdn.jsdelivr" in req.url else None)
        ej = lambda x: page.evaluate(x)
        page.goto(base_url, wait_until="load", timeout=30000)
        page.wait_for_function("window.__mapReady === true && window.__pointsVisible > 1000", timeout=30000)
        # First vibe search - should show download progress
        print("\n  First vibe search (download progress):", flush=True)
        page.fill("input#vibeQ", QUERIES[0])
        page.click("#vibeBtn")
        page.wait_for_timeout(2000)
        vibe_msg = ej("document.getElementById('vibeMsg')?.textContent || ''")
        print(f"    Vibe msg: {vibe_msg!r}", flush=True)
        t0 = time.monotonic()
        results_ready = False
        while time.monotonic() - t0 < 120:
            page.wait_for_timeout(2000)
            active = ej("state.vibeActive || false")
            results = ej("state.vibeResults?.length || 0")
            msg = ej("document.getElementById('vibeMsg')?.textContent || ''")
            if active and results > 0:
                results_ready = True
                print(f"    Results ready in {time.monotonic()-t0:.0f}s: {results} results, msg={msg!r}", flush=True)
                break
            if "failed" in msg.lower() or "unavailable" in msg.lower():
                print(f"    Vibe failed: {msg!r}", flush=True)
                break
        if not results_ready:
            print("    FAIL: No vibe results after 120s", flush=True)
            all_ok = False
        else:
            top10 = ej("""(()=>{
                const r = state.vibeResults?.slice(0,10) || [];
                return r.map(x => ({title: x.title, author: x.author, cosine: x.cosine}));
            })()""")
            print(f"    Top 10 for '{QUERIES[0]}':", flush=True)
            for i, item in enumerate(top10):
                print(f"      {i+1}. {item['title']} by {item['author']} (cosine={item['cosine']})", flush=True)
            progress_requests = [u for u in vibe_requests if "embeddings_q8" in u]
            print(f"    Embeddings requests during first search: {len(progress_requests)}", flush=True)
            for u in progress_requests:
                print(f"      {u}", flush=True)
        # Run remaining 4 queries
        all_results = []
        for qi, q in enumerate(QUERIES[1:], 1):
            print(f"\n  Vibe search {qi+1}/5: '{q}':", flush=True)
            page.fill("input#vibeQ", q)
            page.click("#vibeBtn")
            page.wait_for_timeout(3000)
            t0 = time.monotonic()
            results_ready = False
            while time.monotonic() - t0 < 60:
                page.wait_for_timeout(1000)
                active = ej("state.vibeActive || false")
                results = ej("state.vibeResults?.length || 0")
                if active and results > 0:
                    results_ready = True
                    break
            if results_ready:
                top10 = ej("""(()=>{
                    const r = state.vibeResults?.slice(0,10) || [];
                    return r.map(x => ({title: x.title, author: x.author, cosine: x.cosine}));
                })()""")
                all_results.append(top10)
                print(f"    Top 10:", flush=True)
                for i, item in enumerate(top10):
                    print(f"      {i+1}. {item['title']} by {item['author']} (cosine={item['cosine']})", flush=True)
            else:
                print(f"    FAIL: No results", flush=True)
                all_ok = False
        # Check lists are different
        if len(all_results) >= 4:
            titles_lists = [[item['title'] for item in r] for r in all_results]
            all_different = True
            for i in range(len(titles_lists)):
                for j in range(i+1, len(titles_lists)):
                    overlap = len(set(titles_lists[i]) & set(titles_lists[j]))
                    if overlap > 3:
                        all_different = False
                        print(f"    Lists {i+1} and {j+1} have {overlap} common titles (too many)", flush=True)
            print(f"    All 5 lists clearly different: {all_different}", flush=True)
            if not all_different:
                all_ok = False
        # Second search should not re-download embeddings
        print("\n  Second search (no re-download):", flush=True)
        requests_before = len(vibe_requests)
        page.fill("input#vibeQ", QUERIES[0])
        page.click("#vibeBtn")
        page.wait_for_timeout(5000)
        requests_after = len(vibe_requests)
        new_embedding_requests = [u for u in vibe_requests[requests_before:] if "embeddings_q8" in u]
        print(f"    New embeddings requests: {len(new_embedding_requests)}", flush=True)
        for u in new_embedding_requests:
            print(f"      {u}", flush=True)
        no_redownload = len(new_embedding_requests) == 0
        print(f"    No re-download: {no_redownload}", flush=True)
        if not no_redownload:
            all_ok = False
        ok = all_ok and len(errors) == 0
        print(f"\n  RESULT: {'PASS' if ok else 'FAIL'}", flush=True)
        if errors:
            for e in errors[:5]: print(f"  ERROR: {e}", flush=True)
        browser.close()
    return ok

if __name__ == "__main__":
    ok = run(BASE_URL)
    sys.exit(0 if ok else 1)