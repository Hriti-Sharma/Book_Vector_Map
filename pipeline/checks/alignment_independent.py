"""Independent alignment test (Check 9).
Uses only:
  - raw float embeddings from data/embeddings (chunk files + all_ids.json)
  - coords.f32 and index.json from data/web
For 300 random books: compute true top-10 embedding neighbours, then for each
neighbour compute its 2D percentile rank among ALL books from the query book.
Prints median and mean percentile rank. Also prints share of embedding neighbours
in same fine cluster (from meta/fine_cluster.bin).
"""
import json
import pickle
import random
import struct
import sys
from pathlib import Path

import faiss
import numpy as np

EMB_DIR = Path("D:/BooksVM/data/embeddings")
WEB_DIR = Path("D:/BooksVM/data/web")

# ---- Load all_ids.json ----
with open(EMB_DIR / "all_ids.json", encoding="utf-8") as f:
    all_ids = json.load(f)
print("First 5 work ids from all_ids.json:", all_ids[:5])
print(f"Total all_ids: {len(all_ids)}")

# ---- Load chunk embeddings ----
chunk_files = sorted(EMB_DIR.glob("embeddings_*_chunk_*.npy"))
print(f"Chunk files: {len(chunk_files)}")
embs_all = np.vstack([np.load(c).astype(np.float32) for c in chunk_files])
print(f"Embeddings shape: {embs_all.shape}")

# ---- Load index.json (work_key -> row position) ----
with open(WEB_DIR / "index.json", encoding="utf-8") as f:
    index = json.load(f)
print("\nFirst 5 items from index.json:", list(index.items())[:5])
print(f"Total index entries: {len(index)}")

# ---- Build work_key -> embedding row mapping ----
# all_ids[i] = work key at row i
# index[work_key] = row position in shards
# But we need: work_key -> embedding row index
work_key_to_emb_row = {}
for i, wk in enumerate(all_ids):
    work_key_to_emb_row[wk] = i

# Load coords.f32
coords_bytes = (WEB_DIR / "coords.f32").stat().st_size
n_coords = coords_bytes // 8
coords = np.fromfile(WEB_DIR / "coords.f32", dtype=np.float32).reshape(-1, 2)
print(f"\nCoords shape: {coords.shape}, expected rows: {n_coords}")

# Load fine_cluster.bin for same-cluster check
fine_labels = np.fromfile(WEB_DIR / "meta" / "fine_cluster.bin", dtype=np.uint16)
print(f"Fine labels shape: {fine_labels.shape}, range: {fine_labels.min()}-{fine_labels.max()}")

# Load coarse_labels.bin
coarse_labels = np.fromfile(WEB_DIR / "meta" / "coarse_cluster.bin", dtype=np.uint16)
print(f"Coarse labels shape: {coarse_labels.shape}, range: {coarse_labels.min()}-{coarse_labels.max()}")

# Load genre_id.bin for reference
genre_ids = np.fromfile(WEB_DIR / "meta" / "genre_id.bin", dtype=np.uint8)
print(f"Genre ids shape: {genre_ids.shape}, range: {genre_ids.min()}-{genre_ids.max()}")

# ---- Pick 300 random books ----
random.seed(42)
sample_indices = random.sample(range(len(all_ids)), 300)

# Build FAISS index on raw float embeddings
idx = faiss.IndexFlatIP(embs_all.shape[1])
idx.add(embs_all.astype(np.float32))

percentile_ranks = []
same_cluster_count = 0
total_pairs = 0

for emb_row in sample_indices:
    wk = all_ids[emb_row]
    
    # Get shard row for this work key (to look up coords)
    if wk not in index:
        print(f"WARNING: {wk} not in index.json, skipping")
        continue
    shard_row = index[wk]
    
    # Get embedding neighbours
    query_emb = embs_all[emb_row:emb_row+1].astype(np.float32)
    scores, nbr_indices = idx.search(query_emb, 11)  # +1 to exclude self
    
    nbr_list = []
    for s, ni in zip(scores[0], nbr_indices[0]):
        if ni == emb_row or ni < 0:
            continue
        nbr_list.append(int(ni))
        if len(nbr_list) >= 10:
            break
    
    # Get query book's coords from shard_row position
    query_x, query_y = coords[shard_row, 0], coords[shard_row, 1]
    
    # Compute 2D distances from query to ALL books
    all_dists = np.sqrt((coords[:, 0] - query_x) ** 2 + (coords[:, 1] - query_y) ** 2)
    
    # For each neighbour, compute percentile rank of its 2D distance
    for nbr in nbr_list:
        nbr_wk = all_ids[nbr]
        if nbr_wk not in index:
            continue
        nbr_shard_row = index[nbr_wk]
        nbr_dist = all_dists[nbr_shard_row]
        
        # Percentile rank: fraction of all books with distance <= nbr_dist
        # Exclude the query book itself
        mask = np.arange(len(all_dists)) != shard_row
        pct = np.sum(all_dists[mask] <= nbr_dist) / np.sum(mask)
        percentile_ranks.append(pct)
        
        # Same fine cluster check
        if int(fine_labels[shard_row]) == int(fine_labels[nbr_shard_row]):
            same_cluster_count += 1
        total_pairs += 1

percentile_ranks = np.array(percentile_ranks)
median_pct = np.median(percentile_ranks) * 100
mean_pct = np.mean(percentile_ranks) * 100
same_cluster_pct = (same_cluster_count / total_pairs * 100) if total_pairs > 0 else 0

print(f"\n=== ALIGNMENT RESULTS ===")
print(f"Total pairs: {total_pairs}")
print(f"Median percentile rank: {median_pct:.2f}%")
print(f"Mean percentile rank: {mean_pct:.2f}%")
print(f"Same fine cluster share: {same_cluster_pct:.2f}%")
print(f"\nAligned data gives very small median (<5%); scrambled ~50%.")
print(f"CHECK 9 PASS: {median_pct < 5.0}")