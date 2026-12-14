"""D9 RELEASE GATE."""
from __future__ import annotations
import os, sys, subprocess, time
from pathlib import Path

ROOT = Path("D:/BooksVM")
CHECKS = ROOT / "pipeline" / "checks"

URLS = [
    ("web",        "http://localhost:8001/web/index.html"),
    ("subpath",    "http://localhost:8010/Book_Vector_Map/index.html"),
]

SCHEMES = ("light", "dark")
TIMEOUT = 300

def run_cmd(cmd, env_extra, label, timeout=TIMEOUT):
    env = os.environ.copy()
    env.update(env_extra)
    t0 = time.monotonic()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env, cwd=str(ROOT))
        elapsed = time.monotonic() - t0
        output = proc.stdout + "\nSTDERR:\n" + proc.stderr
        ok = proc.returncode == 0
        measured = ""
        for line in output.splitlines():
            if line.strip().startswith("RESULT:"):
                measured = line.strip()
                break
        if not measured:
            measured = f"rc={proc.returncode} elapsed={elapsed:.0f}s"
        return ok, measured, output
    except subprocess.TimeoutExpired:
        return False, f"TIMEOUT>{timeout}s", f"COMMAND TIMEOUT: {' '.join(cmd)}"
    except Exception as e:
        return False, f"ERROR: {e}", str(e)

def parse_result(output):
    for line in output.splitlines():
        if line.strip().startswith("RESULT:"):
            rest = line.strip()[len("RESULT:"):].strip()
            if rest.startswith("PASS"):
                return "PASS", rest
            if rest.startswith("FAIL"):
                return "FAIL", rest
    for line in output.splitlines():
        if "RESULT" in line.upper() and ("PASS" in line or "FAIL" in line):
            if "PASS" in line:
                return "PASS", line.strip()
            if "FAIL" in line:
                return "FAIL", line.strip()
    return "FAIL", "no RESULT line"

def main():
    rows = []
    all_pass = True

    # ---- verify_export.py (missing -> FAIL) ----
    ve = CHECKS / "verify_export.py"
    if not ve.exists():
        for url_name, url in URLS:
            for scheme in SCHEMES:
                rows.append(("verify_export", url, "n/a", "n/a", scheme, "FAIL", "verify_export.py missing"))
                all_pass = False
    else:
        for url_name, url in URLS:
            for scheme in SCHEMES:
                ok, measured, out = run_cmd(
                    [sys.executable, str(ve), url],
                    {"BASE_URL": url},
                    "verify_export",
                )
                status, meas = parse_result(out)
                rows.append(("verify_export", url, "n/a", "n/a", scheme, status, meas))
                if status != "PASS":
                    all_pass = False
    # ---- view_test.py ----
    view_vps = [("1600x900", 1600, 900), ("1280x720", 1280, 720), ("390x844", 390, 844), ("1600x730", 1600, 730)]
    for url_name, url in URLS:
        for scheme in SCHEMES:
            for vp_name, w, h in view_vps:
                ok, measured, out = run_cmd(
                    [sys.executable, str(CHECKS / "view_test.py"), scheme, vp_name],
                    {"BASE_URL": url},
                    f"view_test {scheme} {vp_name}",
                )
                status, meas = parse_result(out)
                rows.append(("view_test", url, vp_name, "1", scheme, status, meas))
                if status != "PASS":
                    all_pass = False
    # ---- click_test.py ----
    click_vps = [("1600x900",), ("1280x720",), ("390x844",)]
    for url_name, url in URLS:
        for scheme in SCHEMES:
            for (vp_name,) in click_vps:
                ok, measured, out = run_cmd(
                    [sys.executable, str(CHECKS / "click_test.py"), scheme, vp_name],
                    {"BASE_URL": url},
                    f"click_test {scheme} {vp_name}",
                )
                status, meas = parse_result(out)
                rows.append(("click_test", url, vp_name, "1", scheme, status, meas))
                if status != "PASS":
                    all_pass = False
    # ---- connections_test.py ----
    for url_name, url in URLS:
        for scheme in SCHEMES:
            ok, measured, out = run_cmd(
                [sys.executable, str(CHECKS / "connections_test.py")],
                {"BASE_URL": url},
                f"connections_test {scheme}",
            )
            status, meas = parse_result(out)
            rows.append(("connections_test", url, "1600x730", "1", scheme, status, meas))
            if status != "PASS":
                all_pass = False
    # ---- page_interaction_test.py ----
    pi_vps = [("1600x900",), ("1280x720",), ("390x844",)]
    for url_name, url in URLS:
        for scheme in SCHEMES:
            for (vp_name,) in pi_vps:
                ok, measured, out = run_cmd(
                    [sys.executable, str(CHECKS / "page_interaction_test.py"), scheme, vp_name],
                    {"BASE_URL": url},
                    f"page_interaction {scheme} {vp_name}",
                )
                status, meas = parse_result(out)
                rows.append(("page_interaction", url, vp_name, "1", scheme, status, meas))
                if status != "PASS":
                    all_pass = False
    # ---- DPR gate ----
    dpr_vps = [("1600x730", 1600, 730), ("1600x900", 1600, 900), ("390x844", 390, 844)]
    dprs_str = "1,1.25,1.5,1.75,2,2.25,2.5,3"
    for url_name, url in URLS:
        for scheme in SCHEMES:
            for vp_name, w, h in dpr_vps:
                ok, measured, out = run_cmd(
                    [sys.executable, str(CHECKS / "click_test.py"), "--dpr-gate", scheme, vp_name],
                    {"BASE_URL": url},
                    f"click_dpr_gate {scheme} {vp_name}",
                    timeout=600,
                )
                status, meas = parse_result(out)
                rows.append(("click_dpr_gate", url, vp_name, dprs_str, scheme, status, meas))
                if status != "PASS":
                    all_pass = False

                ok, measured, out = run_cmd(
                    [sys.executable, str(CHECKS / "view_test.py"), "--dpr-gate", scheme, vp_name],
                    {"BASE_URL": url},
                    f"view_dpr_gate {scheme} {vp_name}",
                    timeout=600,
                )
                status, meas = parse_result(out)
                rows.append(("view_dpr_gate", url, vp_name, dprs_str, scheme, status, meas))
                if status != "PASS":
                    all_pass = False
    # ---- mobile touch tests ----
    for url_name, url in URLS:
        ok, measured, out = run_cmd(
            [sys.executable, str(CHECKS / "s4_phone_touch_test.py")],
            {"BASE_URL": url},
            f"mobile_touch {url_name}",
        )
        status, meas = parse_result(out)
        rows.append(("mobile_touch", url, "390x844", "3", "light", status, meas))
        if status != "PASS":
            all_pass = False
    # ---- filter tests ----
    for url_name, url in URLS:
        for scheme in SCHEMES:
            ok, measured, out = run_cmd(
                [sys.executable, str(CHECKS / "filter_test.py")],
                {"BASE_URL": url},
                f"filter_test {scheme} {url_name}",
            )
            status, meas = parse_result(out)
            rows.append(("filter_test", url, "1600x900/390x844", "1", scheme, status, meas))
            if status != "PASS":
                all_pass = False
    # ---- Print ONE table ----
    print("\n" + "=" * 130)
    print("RELEASE GATE RESULTS")
    print("=" * 130)
    hdr = f"{'test':<22} {'url':<45} {'viewport':<14} {'dsf':<24} {'scheme':<8} {'status':<8} {'measured value / target'}"
    print(hdr)
    print("-" * 130)
    for test, url, vp, dsf, scheme, status, meas in rows:
        url_short = url.replace("http://localhost:8001", "web:8001").replace("http://localhost:8010", "sub:8010")
        print(f"{test:<22} {url_short:<45} {vp:<14} {dsf:<24} {scheme:<8} {status:<8} {meas}")
    print("-" * 130)

    n_pass = sum(1 for r in rows if r[5] == "PASS")
    n_fail = sum(1 for r in rows if r[5] != "PASS")
    print(f"\n  Total: {len(rows)}  PASS: {n_pass}  FAIL: {n_fail}", flush=True)
    print(f"  RESULT: {'PASS' if all_pass else 'FAIL'}", flush=True)
    sys.exit(0 if all_pass else 1)

if __name__ == "__main__":
    main()
