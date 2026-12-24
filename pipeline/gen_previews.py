"""Generate preview images from exported data/web files.

All paths are computed from the repository root (this file lives in pipeline/),
never the current directory. The script aborts if the repository root is not
the project root directory.
"""
import json, sys
import numpy as np
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

# Repository root: this file lives in pipeline/, so parents[1] is the root.
ROOT = Path(__file__).resolve().parents[1]
EXPECTED_ROOT = Path(__file__).resolve().parents[1]
if ROOT != EXPECTED_ROOT:
    print(f"ABORT: repository root is {ROOT}, expected {EXPECTED_ROOT}", file=sys.stderr)
    sys.exit(1)

WEB_DIR = ROOT / "data" / "web"
PREVIEWS_DIR = ROOT / "data" / "previews"
PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)

# Load coords
print("Loading coords.f32...")
coords_path = WEB_DIR / "coords.f32"
coords = np.fromfile(coords_path, dtype=np.float32).reshape(-1, 2)
print(f"  Coords shape: {coords.shape}")

# Load meta
print("Loading meta...")
md = WEB_DIR / "meta"
genre_ids = np.fromfile(md / "genre_id.bin", dtype=np.uint8)
fine_labels = np.fromfile(md / "fine_cluster.bin", dtype=np.uint16)
coarse_labels = np.fromfile(md / "coarse_cluster.bin", dtype=np.uint16)

with open(md / "meta.json", encoding='utf-8') as f:
    meta = json.load(f)
genre_names = meta['genre_names']
genre_colors = meta['genre_colors']

print(f"  genre_ids range: {genre_ids.min()}-{genre_ids.max()}")
print(f"  fine_labels range: {fine_labels.min()}-{fine_labels.max()}")
print(f"  coarse_labels range: {coarse_labels.min()}-{coarse_labels.max()}")

# Preview 1: Genre
print("\nGenerating preview_genre.png...")
fig, ax = plt.subplots(figsize=(12, 10))
for g in sorted(set(genre_ids)):
    mask = genre_ids == g
    gname = genre_names[g] if g < len(genre_names) else f"Genre {g}"
    color = genre_colors.get(gname, '#888888')
    ax.scatter(coords[mask, 0], coords[mask, 1], c=color, s=1, alpha=0.6, label=gname)
ax.set_title(f"Books by Genre (N={len(coords)})", fontsize=14)
ax.legend(bbox_to_anchor=(1.05, 1), loc='upper left', fontsize=8, ncol=2)
ax.set_xlabel('UMAP 1')
ax.set_ylabel('UMAP 2')
plt.tight_layout()
out1 = PREVIEWS_DIR / "preview_genre.png"
plt.savefig(out1, dpi=150, bbox_inches='tight')
plt.close()
print(f"  Saved: {out1}")

# Preview 2: Cluster
print("\nGenerating preview_cluster.png...")
fig, ax = plt.subplots(figsize=(12, 10))
unique_fine = sorted(set(fine_labels))
cmap = plt.cm.tab20
for i, fc in enumerate(unique_fine):
    mask = fine_labels == fc
    color = cmap(i % 20)
    ax.scatter(coords[mask, 0], coords[mask, 1], c=[color], s=1, alpha=0.6)
ax.set_title(f"Books by Fine Cluster (N={len(coords)}, {len(unique_fine)} clusters)", fontsize=14)
ax.set_xlabel('UMAP 1')
ax.set_ylabel('UMAP 2')
plt.tight_layout()
out2 = PREVIEWS_DIR / "preview_cluster.png"
plt.savefig(out2, dpi=150, bbox_inches='tight')
plt.close()
print(f"  Saved: {out2}")

print("\nDone!")