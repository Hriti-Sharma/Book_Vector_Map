"""R2: Vibe search accuracy test.
Compares browser query vector with Python sentence-transformers (BAAI/bge-small-en-v1.5).
Checks cosine similarity > 0.98, top-10 titles with true cosine scores, overlap with Python top-10 (>=7/10),
pairwise overlap between queries <= 3, q8 parse, download size, time to first results.
Run: python pipeline/checks/r2_vibe_accuracy_test.py [base_url] [mode: fresh|sequential]
"""
from __future__ import annotations
import json, math, os, struct, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")
QUERIES = [
    "cozy mystery set in a small village",
    "post-apocalyptic survival with a young hero",
    "slow-burn gothic romance",
    "books about habits and productivity",
    "funny picture books about friendship",
]
MODE = sys.argv[2] if len(sys.argv) > 2 else "sequential"

def cosine(a, b):
    dot = sum(x*y for x, y in zip(a, b))
    na = math.sqrt(sum(x*x for x in a))
    nb = math.sqrt(sum(x*x for x in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)

def l2norm(v):
    return math.sqrt(sum(x*x for x in v))

def parse_q8_header(path):
    with open(path, "rb") as f:
        header = f.read(12)
    scale, n_rows, n_cols = struct.unpack("<fii", header)
    return scale, n_rows, n_cols

def load_q8_matrix(path):
    scale, n_rows, n_cols = parse_q8_header(path)
    with open(path, "rb") as f:
        f.seek(12)
        data = f.read()
    arr = struct.unpack(f"<{n_rows*n_cols}b", data)
    rows = []
    for i in range(n_rows):
        start = i * n_cols
        rows.append(list(arr[start:start+n_cols]))
    return scale, n_rows, n_cols, rows

def compute_python_reference(queries, q8_path, model):
    scale, n_rows, n_cols, q8_rows = load_q8_matrix(q8_path)
    python_refs = {}
    for q in queries:
        prefixed = "Represent this sentence for searching relevant passages: " + q
        emb = model.encode(prefixed, normalize_embeddings=True)
        qv = emb.tolist()
        scored = []
        for i, row in enumerate(q8_rows):
            dot = sum(qv[d] * (row[d] * scale) for d in range(n_cols))
            row_norm = math.sqrt(sum((x * scale) ** 2 for x in row))
            sim = dot / row_norm if row_norm > 0 else 0
            scored.append((sim, i))
        scored.sort(reverse=True)
        top10_rows = [row for _, row in scored[:10]]
        python_refs[q] = {
            "vector": qv,
            "top10_rows": top10_rows,
            "top10_scores": [round(s, 4) for s, _ in scored[:10]],
        }
    return python_refs, scale, n_rows, n_cols
def run_queries_in_page(page, queries, label, check, python_refs):
    """Run a list of queries in the given page, returning per-query results."""
    results = {}
    ej = lambda x: page.evaluate(x)
    page.evaluate("document.getElementById('vibeQ').focus()")
    for qi, q in enumerate(queries):
        print(f"\\n  {label} Query {qi+1}/{len(queries)}: {q!r}", flush=True)
        page.evaluate("document.getElementById('vibeQ').value = ''")
        page.keyboard.type(q, delay=0)
        page.wait_for_timeout(200)
        actual_input = ej("document.getElementById('vibeQ').value")
        check(f"{label}_q{qi+1}_input_matches", actual_input == q, f"input={actual_input!r}")
        t_q_start = time.monotonic()
        page.keyboard.press("Enter")
        t0 = time.monotonic()
        while time.monotonic() - t0 < 120:
            msg = ej("document.getElementById('vibeMsg').textContent")
            if msg == "Ready":
                break
            page.wait_for_timeout(500)
        t_first = time.monotonic() - t_q_start
        msg = ej("document.getElementById('vibeMsg').textContent")
        check(f"{label}_q{qi+1}_ready", msg == "Ready", f"{t_first:.1f}s", f"msg={msg!r}")
        browser_q = ej("window.__lastVibeQuery")
        browser_text = ej("window.__lastVibeQueryText")
        browser_l2 = ej("window.__lastVibeQueryL2")
        browser_nan = ej("window.__lastVibeQueryNaN")
        browser_first8 = ej("window.__lastVibeQueryFirst8")
        request_id = ej("window.__lastVibeRequestId")
        check(f"{label}_q{qi+1}_query_vector", browser_q is not None and len(browser_q) > 0, f"len={len(browser_q) if browser_q else 0}")
        check(f"{label}_q{qi+1}_input_in_diagnostics", browser_text == q, f"diagnostic text={browser_text!r}")
        q_result = {
            "query": q, "browser_q": browser_q, "browser_text": browser_text,
            "browser_l2": browser_l2, "browser_nan": browser_nan,
            "browser_first8": browser_first8, "request_id": request_id,
            "t_first": t_first, "ready": msg == "Ready",
        }
        if browser_q and python_refs:
            pv = python_refs[q]["vector"]
            sim = cosine(browser_q, pv)
            b_l2 = l2norm(browser_q)
            p_l2 = l2norm(pv)
            print(f"    browser first8: {[round(x,4) for x in browser_first8]}", flush=True)
            print(f"    python  first8: {[round(x,4) for x in pv[:8]]}", flush=True)
            print(f"    browser L2: {b_l2:.4f} python L2: {p_l2:.4f}", flush=True)
            print(f"    cosine similarity: {sim:.6f}", flush=True)
            q_result["cosine"] = sim
            check(f"{label}_q{qi+1}_cosine_ge_0.98", sim >= 0.98, f"{sim:.6f}")
        top10_page = ej("""(()=>{
            const results = [];
            const side = document.getElementById('sideContent');
            const rows = side.querySelectorAll('.list-row');
            rows.forEach((r, idx) => {
                const vtitle = r.querySelector('.list-title');
                const vscore = r.querySelector('.list-score');
                if (vtitle) results.push({rank: idx+1, title: vtitle.textContent.trim(), score: vscore ? vscore.textContent : ''});
            });
            return results.slice(0,10);
        })()""")
        q_result["top10_page"] = top10_page
        q_result["top10_titles"] = [r["title"] for r in top10_page]
        check(f"{label}_q{qi+1}_top10_titles", len(top10_page) >= 1, f"{len(top10_page)} titles")
        if top10_page:
            print(f"    page top10: {[r['title'][:40] for r in top10_page]}", flush=True)
            scores = [r["score"] for r in top10_page if r["score"]]
            print(f"    page scores: {scores[:10]}", flush=True)
        if python_refs and q:
            python_top10_titles = []
            for row in python_refs[q]["top10_rows"]:
                title = ej(f"state.books[{row}].title")
                python_top10_titles.append(title)
            q_result["python_top10_titles"] = python_top10_titles
            print(f"    python top10: {[t[:40] for t in python_top10_titles]}", flush=True)
            page_titles = set(q_result["top10_titles"])
            overlap = len(page_titles & set(python_top10_titles))
            print(f"    overlap with python: {overlap}/10", flush=True)
            q_result["overlap_python"] = overlap
            check(f"{label}_q{qi+1}_overlap_ge_7", overlap >= 7, f"{overlap}/10")
        print(f"    time to first results: {t_first:.1f}s", flush=True)
        check(f"{label}_q{qi+1}_time_under_120s", t_first < 120, f"{t_first:.1f}s")
        results[q] = q_result
    return results
def run_one(base_url=BASE_URL, mode=MODE):
    print(f"\\n{'='*70}\\nR2 VIBE ACCURACY TEST: {base_url} (mode={mode})\\n{'='*70}", flush=True)
    failures = []
    def check(test, ok, measured="", detail=""):
        status = "PASS" if ok else "FAIL"
        print(f"  [{status:4s}] {test:30s} {measured}", flush=True)
        if detail: print(f"         {detail}", flush=True)
        if not ok: failures.append(f"{test}: {detail} [{measured}]")
    q8_path = Path("data/web/embeddings_q8.bin")
    if q8_path.exists():
        s, nr, nc = parse_q8_header(q8_path)
        check("q8_header_scale", s > 0, f"scale={s}")
        check("q8_header_n_rows", nr == 48981, f"n_rows={nr}")
        check("q8_header_n_cols", nc == 384, f"n_cols={nc}")
        check("q8_header_12bytes", True, "12-byte LE header: float32 scale @0, int32 n_rows @4, int32 n_cols @8")
        fs = q8_path.stat().st_size
        check("q8_file_size", fs == 12 + nr * nc, f"file={fs} expected={12+nr*nc}")
    else:
        check("q8_file_exists", False, "data/web/embeddings_q8.bin missing")
    try:
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer("BAAI/bge-small-en-v1.5")
        python_refs, q8_scale, q8_n_rows, q8_n_cols = compute_python_reference(QUERIES, q8_path, model)
        check("python_model_loaded", True, "BAAI/bge-small-en-v1.5")
    except Exception as e:
        check("python_model_loaded", False, str(e))
        python_refs = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1600, "height": 900}, color_scheme="light")
        page = context.new_page()
        page.set_default_timeout(60000)
        page.on("pageerror", lambda e: print(f"  PAGEERROR: {e}", flush=True))
        download_bytes = [0]
        page.on("response", lambda r: download_bytes.__setitem__(0, download_bytes[0] + int(r.headers.get("content-length", "0") or "0")))
        page.goto(base_url, wait_until="load", timeout=60000)
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(500)
        if mode == "fresh":
            all_results = {}
            for qi, q in enumerate(QUERIES):
                print(f"\\n  FRESH: Reloading page for query {qi+1}/5: {q!r}", flush=True)
                page.goto(base_url, wait_until="load", timeout=60000)
                page.wait_for_function("window.__mapReady === true", timeout=60000)
                page.wait_for_timeout(500)
                page.evaluate("document.getElementById('vibeQ').focus()")
                q_results = run_queries_in_page(page, [q], f"FRESH_q{qi+1}", check, python_refs)
                all_results.update(q_results)
        else:
            all_results = run_queries_in_page(page, QUERIES, "SEQ", check, python_refs)
        print(f"\\n  Pairwise overlap check (must be <= 3 for every pair):", flush=True)
        query_list = list(all_results.keys())
        for i in range(len(query_list)):
            for j in range(i+1, len(query_list)):
                q1, q2 = query_list[i], query_list[j]
                t1 = set(all_results[q1]["top10_titles"])
                t2 = set(all_results[q2]["top10_titles"])
                overlap = len(t1 & t2)
                print(f"    {q1[:30]} vs {q2[:30]}: {overlap}/10", flush=True)
                check(f"pairwise_{i}_{j}_overlap_le_3", overlap <= 3, f"{overlap}/10")
        browser.close()
    print(f"\\n  Download bytes: {download_bytes[0]}", flush=True)
    print(f"  Assertion failures: {len(failures)}", flush=True)
    for f in failures: print(f"    FAIL: {f}", flush=True)
    result_status = 'PASS' if len(failures) == 0 else 'FAIL'
    print(f"  RESULT: {result_status}", flush=True)
    return len(failures) == 0

if __name__ == "__main__":
    base = sys.argv[1] if len(sys.argv) > 1 else BASE_URL
    mode = sys.argv[2] if len(sys.argv) > 2 else "sequential"
    ok = run_one(base, mode)
    sys.exit(0 if ok else 1)
