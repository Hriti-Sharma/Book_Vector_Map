"""C7: Vibe search fidelity - Python float vs browser q8 comparison."""
import json, pickle, struct
import numpy as np
import faiss
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config

MODELS_DIR = config.DATA_DIR / "models"
WEB_DIR = config.DATA_DIR / "web"
ED = config.DATA_DIR / "embeddings"

QUERIES = [
    "cozy mystery set in a small village",
    "post-apocalyptic survival with a young hero",
    "slow-burn gothic romance",
    "books about habits and productivity",
    "funny picture books about friendship"
]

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
    
    # Load q8 embeddings
    q8_path = WEB_DIR / "embeddings_q8.bin"
    with open(q8_path, "rb") as f:
        scale = struct.unpack("<f", f.read(4))[0]
        n_rows, n_cols = struct.unpack("<ii", f.read(8))
        q8_raw = np.fromfile(f, dtype=np.int8).reshape(n_rows, n_cols)
    q8 = q8_raw.astype(np.float32) * scale
    
    with open(WEB_DIR / "embeddings_q8_ids.json", encoding="utf-8") as f:
        q8_ids = json.load(f)
    
    q8id_to_row = {}
    for i, wk in enumerate(q8_ids):
        if wk in all_ids:
            q8id_to_row[i] = all_ids.index(wk)
    
    # Build FAISS index for float embeddings
    idx_float = faiss.IndexFlatIP(embs.shape[1])
    idx_float.add(embs.astype(np.float32))
    
    # Build FAISS index for q8 embeddings
    idx_q8 = faiss.IndexFlatIP(q8.shape[1])
    idx_q8.add(q8.astype(np.float32))
    
    # Load sentence-transformers model
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer('all-MiniLM-L6-v2')
    
    print("=== VIBE SEARCH FIDELITY COMPARISON ===\n")
    
    all_overlaps = []
    
    for qi, query in enumerate(QUERIES, 1):
        print(f"\nQuery {qi}: '{query}'")
        
        # Encode query with BGE prefix
        query_text = "Represent this sentence for searching relevant passages: " + query
        q_emb = model.encode([query_text], normalize_embeddings=True)[0].astype(np.float32)
        
        # Python float top-10
        f_scores, f_idxs = idx_float.search(q_emb.reshape(1, -1), 11)
        float_top10 = [int(j) for j in f_idxs[0] if int(j) != 0][:10]  # exclude self if query matches a book
        # Actually we need to search against all books, not exclude self since query isn't in DB
        float_top10 = [int(j) for j in f_idxs[0]][:10]
        float_titles = [df.iloc[j]['title'] for j in float_top10]
        
        # Browser q8 top-10
        q8_emb = q_emb.reshape(1, -1)
        q_scores, q_idxs = idx_q8.search(q8_emb.astype(np.float32), 10)
        q8_top10 = [int(j) for j in q_idxs[0]][:10]
        q8_titles = []
        for j in q8_top10:
            if j in q8id_to_row:
                row = q8id_to_row[j]
                q8_titles.append(df.iloc[row]['title'])
            else:
                q8_titles.append(f"[q8_idx_{j}]")
        
        # Overlap
        float_set = set(float_top10)
        q8_row_set = set()
        for j in q8_top10:
            if j in q8id_to_row:
                q8_row_set.add(q8id_to_row[j])
        overlap = len(float_set & q8_row_set) / 10.0
        all_overlaps.append(overlap)
        
        print(f"  Python float top-10:")
        for j, t in zip(float_top10, float_titles):
            print(f"    {j}: {t}")
        print(f"  Browser q8 top-10:")
        for j, t in zip(q8_top10, q8_titles):
            print(f"    {j}: {t}")
        print(f"  Top-10 overlap: {overlap*100:.1f}%")
    
    print(f"\n=== SUMMARY ===")
    print(f"Average top-10 overlap: {np.mean(all_overlaps)*100:.1f}%")
    for qi, (query, ov) in enumerate(QUERIES, 1):
        print(f"  Q{qi} '{query[:40]}...': {all_overlaps[qi-1]*100:.1f}%")