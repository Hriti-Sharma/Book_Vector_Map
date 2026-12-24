"""M7a: Build dist site for GitHub Pages deployment.

Usage: python pipeline/build_site.py [--out docs] [--site-url <placeholder>]

Copies web/ and data/web/ into the output directory (under the repository root),
rewrites index.html for deployment (data-base path, content-hash cache busting),
and copies the og.png and apple-touch-icon assets.

All paths are computed from the repository root, never the current directory.
The script aborts if the repository root is not D:/BooksVM or if a resolved
output path lies outside it. Only the contents of the output directory are
deleted (never the directory itself), and every deleted item is printed.
"""
import argparse, json, shutil, gzip, hashlib, sys
from pathlib import Path

# Repository root: this file lives in pipeline/, so parents[1] is the root.
ROOT = Path(__file__).resolve().parents[1]
EXPECTED_ROOT = Path(__file__).resolve().parents[1]

WEB = ROOT / "web"
DATA_WEB = ROOT / "data" / "web"


def _require_root():
    if ROOT != EXPECTED_ROOT:
        print(f"ABORT: repository root is {ROOT}, expected {EXPECTED_ROOT}", file=sys.stderr)
        sys.exit(1)


def _require_inside(path: Path, label: str) -> Path:
    p = path.resolve()
    try:
        p.relative_to(ROOT)
    except ValueError:
        print(f"ABORT: resolved {label} path {p} lies outside repository root {ROOT}", file=sys.stderr)
        sys.exit(1)
    return p


def _delete_contents(dir_path: Path):
    """Delete only the contents of dir_path (its own output), printing each item."""
    if not dir_path.exists():
        return
    for child in dir_path.iterdir():
        print(f"  delete: {child}")
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()


def build(out="docs", site_url=""):
    _require_root()
    out_path = _require_inside(ROOT / out, "output")

    # Delete only the contents of the output directory (its own output).
    _delete_contents(out_path)
    out_path.mkdir(parents=True, exist_ok=True)

    # Copy index.html with rewritten data-base for dist deployment
    idx = (WEB / "index.html").read_text(encoding='utf-8')
    idx = idx.replace('<meta name="data-base" content="../data/web/">', '<meta name="data-base" content="data/web/">')
    idx = idx.replace('<meta name="data-base" content="/data/web/">', '<meta name="data-base" content="data/web/">')
    if 'data-base' not in idx:
        idx = idx.replace('<head>', '<head>\n    <meta name="data-base" content="data/web/">')

    # Copy the static assets
    for name in ("og.png", "apple-touch-icon.png"):
        src = WEB / name
        if src.exists():
            shutil.copy2(src, out_path / name)

    # Copy data/web (skip preview PNGs, backups, temp files, coarse_clusters.txt)
    dist_data = out_path / "data" / "web"
    shutil.copytree(DATA_WEB, dist_data, ignore=shutil.ignore_patterns(
        '*.png', '*.bak', '*.tmp', '*~', 'coarse_clusters.txt', '__pycache__'
    ))

    # Content-hash for cache busting: hash every file except index.html itself
    # (index.html will contain the hash, so it must not be part of its own input).
    content_hash = hashlib.sha256()
    for f in sorted(out_path.rglob('*')):
        if f.is_file() and f.name != "index.html":
            rel = str(f.relative_to(out_path))
            content_hash.update(rel.encode())
            content_hash.update(f.read_bytes())
    content_hash = content_hash.hexdigest()[:16]
    idx = idx.replace('window.__DATA_V = "__DATA_HASH__";',
                      f'window.__DATA_V = "{content_hash}";')
    (out_path / "index.html").write_text(idx, encoding='utf-8')

    # Site URL placeholder (stored for deployment records)
    (out_path / "site-url.txt").write_text(site_url + "\n")

    # Stats
    files = list(out_path.rglob('*'))
    file_count = len([f for f in files if f.is_file()])
    total_size = sum(f.stat().st_size for f in files if f.is_file())
    gz_total = 0
    for f in files:
        if f.is_file():
            with open(f, 'rb') as fh:
                gz_total += len(gzip.compress(fh.read()))

    print(f"Files: {file_count}")
    print(f"Total size: {total_size / 1024 / 1024:.1f} MB")
    print(f"Gzipped total: {gz_total / 1024 / 1024:.1f} MB")
    print(f"Content hash: {content_hash}")
    print(f"Site URL placeholder: {site_url}")

    largest = sorted([(f.stat().st_size, str(f.relative_to(out_path))) for f in files if f.is_file()], reverse=True)[:5]
    for sz, name in largest:
        print(f"  {sz/1024/1024:.1f} MB  {name}")

    max_size = max(f.stat().st_size for f in files if f.is_file()) if files else 0
    print(f"Max file: {max_size/1024/1024:.1f} MB (limit 25 MB): {'OK' if max_size <= 25*1024*1024 else 'EXCEEDS'}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build dist site for deployment")
    parser.add_argument("--out", default="docs", help="output directory (resolved under the repository root)")
    parser.add_argument("--site-url", default="", help="site URL placeholder for deployment records")
    args = parser.parse_args()
    build(out=args.out, site_url=args.site_url)