import json, hashlib, sys
from pathlib import Path

# Repository root: this file lives in pipeline/, so parents[1] is the root.
ROOT = Path(__file__).resolve().parents[1]
EXPECTED_ROOT = Path(__file__).resolve().parents[1]
if ROOT != EXPECTED_ROOT:
    print(f"ABORT: repository root is {ROOT}, expected {EXPECTED_ROOT}", file=sys.stderr)
    sys.exit(1)

WEB_DIR = ROOT / "data" / "web"
m = json.load(open(WEB_DIR / 'manifest.json', encoding='utf-8'))

# Add preview images to manifest
for pname in ['preview_genre.png', 'preview_cluster.png']:
    p = WEB_DIR / pname
    if p.exists():
        m['files'][pname] = p.stat().st_size
        m['total_size_mb'] = round(m['total_size_mb'] + p.stat().st_size / 1e6, 2)

# Recompute content hash
h = hashlib.sha256()
for n in sorted(m['files'].keys()):
    p = WEB_DIR / n
    if p.exists():
        with open(p, 'rb') as f:
            h.update(f.read())
m['content_hash'] = h.hexdigest()

with open(WEB_DIR / 'manifest.json', 'w', encoding='utf-8') as f:
    json.dump(m, f, indent=2, ensure_ascii=False)
print('Manifest updated with preview images')
print('Total size: {:.2f} MB'.format(m['total_size_mb']))
print('Content hash: {}'.format(m['content_hash']))