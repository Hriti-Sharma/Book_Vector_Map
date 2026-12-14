"""F1: Hit-testing oracle test - 100% agreement between real clicks and independent oracle.
No JS fallbacks: page.mouse.click / page.touchscreen.tap only.
Oracle computes nearest visible point brute-force from coords.f32 + meta arrays.
"""
from __future__ import annotations
import os, sys, time, math, json, struct
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path("D:/BooksVM")
DATA_WEB = ROOT / "data" / "web"
BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")

def load_coords():
    with open(DATA_WEB / "coords.f32", "rb") as f:
        data = f.read()
    n = len(data) // 4
    vals = struct.unpack("<" + "f" * n, data)
    return vals[0::2], vals[1::2]

def load_genre_ids():
    with open(DATA_WEB / "meta" / "genre_id.bin", "rb") as f:
        return list(f.read())

def load_popularity():
    with open(DATA_WEB / "meta" / "popularity.bin", "rb") as f:
        data = f.read()
    n = (len(data) // 4) * 4
    return list(struct.unpack("<" + "I" * (n // 4), data[:n]))

def load_is_childrens():
    with open(DATA_WEB / "meta" / "is_childrens.bin", "rb") as f:
        return list(f.read())

def load_meta():
    with open(DATA_WEB / "meta" / "meta.json", "r") as f:
        return json.load(f)

class Oracle:
    def __init__(self):
        self.xs = None; self.ys = None; self.genres = None
        self.pop = None; self.is_child = None; self.meta = None
        self.genre_names = None

    def load(self):
        self.xs, self.ys = load_coords()
        self.genres = load_genre_ids()
        self.pop = load_popularity()
        self.is_child = load_is_childrens()
        self.meta = load_meta()
        self.genre_names = self.meta["genre_names"]

    def visible_mask(self, selected_genres, childrens_hidden):
        n = len(self.xs)
        mask = [1] * n
        sg = set(selected_genres)
        for i in range(n):
            ok = True
            if sg and self.genre_names[self.genres[i]] not in sg:
                ok = False
            if ok and childrens_hidden and self.is_child[i]:
                ok = False
            mask[i] = 1 if ok else 0
        return mask

    def to_screen(self, x, y, view, W, H):
        sx = W / 2 + (x - view["cx"]) * view["s"]
        sy = H / 2 - (y - view["cy"]) * view["s"]
        return [sx, sy]

    def nearest(self, cx, cy, view, W, H, mask, radius):
        best = -1; best_d = float('inf')
        for i in range(len(self.xs)):
            if mask[i] != 1:
                continue
            sx, sy = self.to_screen(self.xs[i], self.ys[i], view, W, H)
            if sx < 0 or sx >= W or sy < 0 or sy >= H:
                continue
            d = math.hypot(sx - cx, sy - cy)
            if d > radius:
                continue
            if d < best_d - 0.5 or (abs(d - best_d) <= 0.5 and self.pop[i] > self.pop[best]):
                best_d = d; best = i
        return best, best_d if best >= 0 else None

def ej(page, expr):
    return page.evaluate(expr)

def wait_idle(page, timeout_ms=6000):
    t0 = time.monotonic()
    while (time.monotonic() - t0) * 1000 < timeout_ms:
        if not ej(page, "window.__viewAnimating === true"):
            break
        page.wait_for_timeout(20)
    page.wait_for_timeout(50)

def get_view(page):
    return ej(page, "window.__view")

def get_canvas_size(page):
    return ej(page, "window.__canvasSize")

def get_sel(page):
    return ej(page, "state.sel")

def canvas_rect(page):
    return ej(page, "(()=>{const r=document.getElementById('mapCanvas').getBoundingClientRect();return{l:r.left,t:r.top,w:r.width,h:r.height};})()")

def click_at(page, x, y):
    page.mouse.click(x, y)

def tap_at(page, x, y):
    page.touchscreen.tap(x, y)

def run_scenario(page, oracle, scheme, vp_name, vp_w, vp_h, dpr, label, radius,
                 n_clicks=200, zoom_first=False, resize_first=False,
                 filter_genre=None, use_touch=False):
    failures = []
    misses = []
    page.wait_for_function("window.__mapReady === true", timeout=30000)
    page.wait_for_timeout(500)

    if filter_genre:
        genre_names = ej(page, "state.meta.genre_names")
        chip_idx = None
        for i, g in enumerate(genre_names):
            if g == filter_genre:
                chip_idx = i
                break
        if chip_idx is not None:
            chip_rect = ej(page, f"document.querySelectorAll('#legend .chip')[{chip_idx}].getBoundingClientRect()")
            cx = chip_rect['left'] + chip_rect['width'] / 2
            cy = chip_rect['top'] + chip_rect['height'] / 2
            if use_touch:
                page.touchscreen.tap(cx, cy)
            else:
                page.mouse.click(cx, cy)
            page.wait_for_timeout(800)
            wait_idle(page)

    if zoom_first:
        page.mouse.wheel(0, -300)
        page.wait_for_timeout(500)
        wait_idle(page)

    if resize_first:
        page.set_viewport_size({"width": vp_w // 2, "height": vp_h // 2})
        page.wait_for_timeout(300)
        page.set_viewport_size({"width": vp_w, "height": vp_h})
        page.wait_for_timeout(300)
        wait_idle(page)

    visible_indices = ej(page, """
        (()=>{
            const cs = window.__canvasSize;
            const out = [];
            for(let i=0;i<state.books.length;i++){
                const p = window.__screenPos(i);
                if(p[0]>=0&&p[0]<cs.W&&p[1]>=0&&p[1]<cs.H && state.visibleMask && state.visibleMask[i]===1)
                    out.push(i);
            }
            return out;
        })()
    """)

    view = get_view(page)
    cs = get_canvas_size(page)
    selected_genres = ej(page, "Array.from(state.selectedGenres)")
    childrens_hidden = ej(page, "state.childrensHidden")
    mask = oracle.visible_mask(selected_genres, childrens_hidden)
    W, H = cs["W"], cs["H"]

    candidates = visible_indices[:n_clicks]
    if len(candidates) < 5:
        failures.append(f"Only {len(candidates)} candidates found")
        return failures, misses

    print(f"  {label}: {len(candidates)} candidates, radius={radius}px, touch={use_touch}", flush=True)

    for click_idx, bi in enumerate(candidates):
        view_before = get_view(page)
        cs_now = get_canvas_size(page)
        W_now, H_now = cs_now["W"], cs_now["H"]

        pos = ej(page, f"window.__screenPos({bi})")
        if not pos:
            continue
        sx, sy = float(pos[0]), float(pos[1])

        if sx < 0 or sx >= W_now or sy < 0 or sy >= H_now:
            continue

        r = canvas_rect(page)
        page_x = r["l"] + sx
        page_y = r["t"] + sy

        page_hit = ej(page, f"window.__testHitGrid({sx}, {sy})")

        if use_touch:
            tap_at(page, page_x, page_y)
        else:
            click_at(page, page_x, page_y)
        # Let the pointerup handler settle state.sel before reading it.
        page.wait_for_timeout(30)

        # Read debug values immediately after click
        debug_hit = ej(page, "window.__debugLastHit")
        debug_sel = ej(page, "window.__debugLastSel")
        page_sel = get_sel(page)
        wait_idle(page)

        view_after = get_view(page)

        oracle_row, oracle_dist = oracle.nearest(sx, sy, view_before, W_now, H_now, mask, radius)

        if page_sel != oracle_row:
            miss_detail = {
                "click_idx": click_idx,
                "book": bi,
                "click_css": [page_x, page_y],
                "click_canvas": [sx, sy],
                "oracle_row": oracle_row,
                "oracle_dist": oracle_dist,
                "page_row": page_sel,
                "page_hitgrid": page_hit,
                "debug_hit": debug_hit,
                "debug_sel": debug_sel,
                "view_before": view_before,
                "view_after": view_after,
                "radius": radius,
                "grid_version": ej(page, "gridVersion"),
            }
            misses.append(miss_detail)
            odist = f"{oracle_dist:.1f}" if oracle_dist is not None else "None"
            ph = f"{page_hit}" if page_hit is not None else "None"
            dh = f"{debug_hit}" if debug_hit is not None else "None"
            ds = f"{debug_sel}" if debug_sel is not None else "None"
            failures.append(f"Click {click_idx}: book={bi} oracle={oracle_row} page={page_sel} hitGrid={ph} debugHit={dh} debugSel={ds} dist={odist}px")

    return failures, misses

def run(base_url):
    oracle = Oracle()
    oracle.load()
    print(f"  Oracle loaded: {len(oracle.xs)} books", flush=True)

    all_failures = []
    all_misses = []

    scenarios = [
        ("first_view_mouse_1600x900", "light", 1600, 900, 1, 8, False, False, None, False),
        ("first_view_mouse_1600x730", "light", 1600, 730, 2.25, 8, False, False, None, False),
        ("after_wheel_zoom_1600x900", "light", 1600, 900, 1, 8, True, False, None, False),
        ("after_resize_1600x900", "light", 1600, 900, 1, 8, False, True, None, False),
        ("with_filter_1600x900", "light", 1600, 900, 1, 8, False, False, "Fantasy", False),
        ("dark_scheme_1600x900", "dark", 1600, 900, 1, 8, False, False, None, False),
        ("mobile_touch_390x844", "light", 390, 844, 3, 16, False, False, None, True),
    ]

    for label, scheme, vp_w, vp_h, dpr, radius, zoom_first, resize_first, filter_genre, use_touch in scenarios:
        print(f"\n  Scenario: {label}", flush=True)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": vp_w, "height": vp_h},
                device_scale_factor=dpr,
                color_scheme=scheme,
                has_touch=use_touch,
                is_mobile=use_touch,
            )
            page = context.new_page()
            page.set_default_timeout(30000)
            page.goto(base_url, wait_until="load", timeout=30000)

            try:
                failures, misses = run_scenario(
                    page, oracle, scheme, f"{vp_w}x{vp_h}", vp_w, vp_h, dpr,
                    label, radius, n_clicks=200,
                    zoom_first=zoom_first, resize_first=resize_first,
                    filter_genre=filter_genre, use_touch=use_touch,
                )
                all_failures.extend([f"[{label}] {f}" for f in failures])
                all_misses.extend([{**m, "scenario": label} for m in misses])

                n_total = 200
                n_pass = n_total - len(misses)
                print(f"    PASS: {n_pass}/{n_total}  FAIL: {len(misses)}", flush=True)
                if misses:
                    for m in misses[:5]:
                        odist = f"{m['oracle_dist']:.1f}" if m['oracle_dist'] is not None else "None"
                        ph = f"{m['page_hitgrid']}" if m['page_hitgrid'] is not None else "None"
                        print(f"    MISS: book={m['book']} oracle={m['oracle_row']} page={m['page_row']} hitGrid={ph} dist={odist}px", flush=True)

            finally:
                browser.close()

    ok = len(all_failures) == 0
    print(f"\n  TOTAL: {len(all_failures)} failures across all scenarios", flush=True)
    for m in all_misses[:10]:
        odist = f"{m['oracle_dist']:.1f}" if m['oracle_dist'] is not None else "None"
        ph = f"{m['page_hitgrid']}" if m['page_hitgrid'] is not None else "None"
        print(f"    MISS [{m['scenario']}]: book={m['book']} oracle={m['oracle_row']} page={m['page_row']} hitGrid={ph} dist={odist}px", flush=True)
    print(f"  RESULT: {'PASS' if ok else 'FAIL'}", flush=True)
    return ok

if __name__ == "__main__":
    ok = run(BASE_URL)
    sys.exit(0 if ok else 1)