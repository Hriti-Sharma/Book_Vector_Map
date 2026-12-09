import json
import numpy as np
from pathlib import Path
from collections import Counter

WEB_DIR = Path("D:/BooksVM/data/web")

# Load genre_id.bin
genre_ids = np.fromfile(WEB_DIR / "meta" / "genre_id.bin", dtype=np.uint8)

# Load meta.json
with open(WEB_DIR / "meta" / "meta.json", encoding="utf-8") as f:
    meta = json.load(f)

genre_names = meta['genre_names']
genre_ids_map = meta['genre_ids']

# Count
counter = Counter(genre_ids.tolist())
total = len(genre_ids)

print("=== GENRE DISTRIBUTION ===")
for g in sorted(counter.keys()):
    gname = genre_names[g] if g < len(genre_names) else f"Genre {g}"
    c = counter[g]
    pct = 100.0 * c / total
    print(f"  {g:2d} {gname:30s} {c:6d}  ({pct:5.1f}%)")

print(f"\nTotal: {total}")

# Specific genres
for target in ["Classics", "Self-Help", "Other"]:
    g = genre_ids_map.get(target, -1)
    if g >= 0:
        c = counter.get(g, 0)
        pct = 100.0 * c / total
        print(f"\n{target}: id={g}, count={c}, pct={pct:.1f}%")