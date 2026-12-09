"""A7(b): Average overlap between stored shard neighbours and float-embedding top-8."""
import json, pickle, random
import numpy as np
import faiss
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config

MODELS_DIR = config.DATA_DIR / "models"
WEB_DIR = config.DATA_DIR / "web"
ED = config.DATA_DIR / "embeddings"

if __name__ == "__main__":
    with open(MODELS_DIR / "gate1_intermediate.pkl", "rb") as f:
        data = pickle.load(f)
    df = data["df"]
    
    with open(ED / "all_ids.json", encoding="utf-8") as f:
        all_ids_all = json.load(f)
    cf = sorted(ED.glob("embeddings_*_chunk_*.npy"))
    embs_all = np.vstack([np.load(c).astype(np.float32) for c in cf])
    
    i2idx = {w: i for i, w in enumerate(all_ids_all)}
    emb_rows = []
    all_ids = []
    for _, r in df.iterrows():
        wk = r['work_key']
        ei = i2idx.get(wk)
        if ei is not None:
            emb_rows.append(ei)
            all_ids.append(wk)
    embs = embs_all[emb_rows].astype(np.float32)
    
    # Build FAISS index
    idx = faiss.IndexFlatIP(embs.shape[1])
    idx.add(embs.astype(np.float32))
    
    # Load shard neighbours
    with open(WEB_DIR / "index.json", encoding="utf-8") as f:
        shard_index = json.load(f)
    
    shard_cache = {}
    def get_neighbours(wk):
        row = shard_index.get(wk)
        if row is None: return []
        sn = row // 1000; sp = row % 1000
        if sn not in shard_cache:
            with open(WEB_DIR / "shards" / f"shard_{sn:03d}.json", encoding="utf-8") as f:
                shard_cache[sn] = json.load(f)
        return shard_cache[sn][sp].get('neighbours', [])
    
    random.seed(42)
    indices = random.sample(range(len(df)), 100)
    
    overlaps = []
    for i in indices:
        wk = all_ids[i]
        # Stored neighbours from shard
        stored_nbs = get_neighbours(wk)
        stored_ids = set(n['id'] for n in stored_nbs[:8])
        
        # Float embedding top-8 (excluding self)
        f_emb = embs[i:i+1].astype(np.float32)
        f_scores, f_idxs = idx.search(f_emb, 9)  # +1 to exclude self
        float_idxs = [int(j) for j in f_idxs[0] if int(j) != i][:8]
        float_top8 = set(all_ids[j] for j in float_idxs)
        
        overlap = len(stored_ids & float_top8) / 8.0
        overlaps.append(overlap)
    
    avg_overlap = np.mean(overlaps)
    print(f"Average overlap between shard neighbours and float-embedding top-8: {avg_overlap*100:.1f}%")
    print(f"Based on 100 random books")