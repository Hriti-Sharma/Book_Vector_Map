"""A4: Coarse clusters analysis and fix."""
import json, pickle, re, unicodedata
from collections import Counter
from pathlib import Path
import numpy as np
import math
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config

MODELS_DIR = config.DATA_DIR / "models"
WEB_DIR = config.DATA_DIR / "web"

GENERIC_SUBJECTS = {"fiction","fiction, general","general","large type books","new york times bestseller","accessible book","protected daisy","juvenile fiction","juvenile literature","children's fiction","children's literature","english fiction","american fiction","british fiction","literature","fiction in english","novel","novels"}

def clean_label(term):
    s = term.strip()
    s = re.sub(r"^fiction,\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*\([^)]*\)", "", s)
    s = re.sub(r"^series:\s*", "", s, flags=re.IGNORECASE)
    s = s.replace("_", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return s.title()

def is_latin_script(s):
    for c in s:
        if c.isalpha():
            try:
                if 'LATIN' not in unicodedata.name(c): return False
            except ValueError: return False
    return True

if __name__ == "__main__":
    import pickle
    data = pickle.load(open(MODELS_DIR / "gate1_intermediate.pkl", "rb"))
    df = data["df"]
    
    coords = np.fromfile(WEB_DIR / "coords.f32", dtype=np.float32).reshape(-1, 2)
    cc_arr = np.fromfile(WEB_DIR / "meta" / "coarse_cluster.bin", dtype=np.uint16)
    fc_arr = np.fromfile(WEB_DIR / "meta" / "fine_cluster.bin", dtype=np.uint16)
    
    print(f"Loaded {len(df)} books, coarse={len(cc_arr)}, fine={len(fc_arr)}")
    
    # Current coarse cluster sizes
    cc_counter = Counter(cc_arr.tolist())
    print("\nCurrent coarse cluster sizes:")
    for c in sorted(cc_counter.keys()):
        print(f"  Coarse {c}: {cc_counter[c]} books")
    
    # Compute centroids
    centroids = {}
    for c in sorted(cc_counter.keys()):
        mask = cc_arr == c
        centroids[c] = coords[mask].mean(axis=0)
    
    # Find small clusters (< 1000)
    small = [c for c, cnt in cc_counter.items() if cnt < 1000]
    large = [c for c, cnt in cc_counter.items() if cnt >= 1000]
    print(f"\nSmall clusters: {small}")
    print(f"Large clusters: {large}")
    
    # For each small cluster, find nearest large cluster by centroid distance
    def dist(a, b):
        return math.sqrt((a[0]-b[0])**2 + (a[1]-b[1])**2)
    
    reassignments = {}
    for sc in small:
        best_lc = None
        best_d = float('inf')
        for lc in large:
            d = dist(centroids[sc], centroids[lc])
            if d < best_d:
                best_d = d
                best_lc = lc
        reassignments[sc] = (best_lc, best_d)
        print(f"  Coarse {sc} ({cc_counter[sc]} books) -> nearest large Coarse {best_lc} ({cc_counter[best_lc]} books), dist={best_d:.2f}")
    
    # Print top 10 titles for small clusters before merge
    print("\n=== Top 10 titles of small clusters BEFORE merge ===")
    for sc in small:
        mask = cc_arr == sc
        cb = df[mask]
        top_titles = cb.nlargest(10, 'popularity')['title'].tolist()
        print(f"\nCoarse {sc} ({cc_counter[sc]} books):")
        for t in top_titles:
            print(f"  - {t}")
    
    # Print top 10 titles of target clusters before merge  
    print("\n=== Top 10 titles of target clusters BEFORE merge ===")
    for sc, (lc, d) in reassignments.items():
        mask = cc_arr == lc
        cb = df[mask]
        top_titles = cb.nlargest(10, 'popularity')['title'].tolist()
        print(f"\nCoarse {lc} ({cc_counter[lc]} books) - target for {sc}:")
        for t in top_titles:
            print(f"  - {t}")
    
    print("\n=== A4a analysis complete ===")