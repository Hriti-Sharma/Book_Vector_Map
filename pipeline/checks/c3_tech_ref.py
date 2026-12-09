"""C3: Add Technical & Reference genre id 16, applied ONLY to books currently Other."""
import json, pickle, re, unicodedata
from pathlib import Path
import numpy as np
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config

MODELS_DIR = config.DATA_DIR / "models"
WEB_DIR = config.DATA_DIR / "web"

TECH_REF_SUBJECTS = {
    "textbooks", "textbook", "handbooks", "handbook", "manuals", "manual",
    "study and teaching", "reference books", "reference book", "dictionaries",
    "dictionary", "encyclopedias", "encyclopedia", "study guides", "study guide",
    "workbooks", "workbook", "laboratory manuals", "lab manual",
    "pharmacy", "pharmacology", "architecture", "architectural",
    "engineering", "civil engineering", "mechanical engineering", "electrical engineering",
    "mathematics", "math", "calculus", "algebra", "geometry", "statistics",
    "computer programming", "programming", "software", "coding", "software engineering",
    "medicine", "medical", "anatomy", "physiology", "nursing",
    "law", "legal", "jurisprudence", "contracts", "constitutional law",
    "chemistry", "physics", "biology", "computer science", "information technology",
    "accounting", "finance", "business law", "marketing", "management",
    "electronics", "telecommunications", "networking", "database",
    "operations research", "linear algebra", "differential equations"
}

TECH_REF_PHRASES = [
    "textbooks", "handbooks", "manuals", "study and teaching",
    "reference books", "dictionaries", "encyclopedias",
    "pharmacy", "architecture", "engineering", "mathematics",
    "computer programming", "medicine", "law"
]

def strip_accents(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')

def is_tech_ref(subjects):
    sl = [s.lower().strip() for s in subjects]
    ss = " | ".join(sl)
    for s in sl:
        if s in TECH_REF_SUBJECTS:
            return True
    for phrase in TECH_REF_PHRASES:
        if phrase in ss:
            return True
    return False

if __name__ == "__main__":
    import pandas as pd
    import random
    
    gid = np.fromfile(WEB_DIR / "meta" / "genre_id.bin", dtype=np.uint8)
    with open(WEB_DIR / "meta" / "meta.json", encoding="utf-8") as f:
        meta = json.load(f)
    genre_names = meta['genre_names']
    genre_ids = meta['genre_ids']
    
    other_id = genre_ids["Other"]
    print(f"Other id: {other_id}")
    print(f"Current Other count: {(gid == other_id).sum()}")
    
    data = pickle.load(open(MODELS_DIR / "gate1_intermediate.pkl", "rb"))
    df = data["df"]
    
    other_indices = np.where(gid == other_id)[0]
    print(f"Total Other books: {len(other_indices)}")
    
    tech_ref_indices = []
    for i in other_indices:
        r = df.iloc[i]
        subjects = list(r['subjects']) if hasattr(r['subjects'], '__iter__') else []
        if is_tech_ref(subjects):
            tech_ref_indices.append(i)
    
    print(f"Books matching Tech & Reference from Other: {len(tech_ref_indices)}")

    new_id = 16
    new_gid = gid.copy()
    new_gid[tech_ref_indices] = new_id

    new_other_count = (new_gid == other_id).sum()
    print(f"New Other count: {new_other_count} (took {len(tech_ref_indices)} from Other)")
    print(f"New Tech & Reference count: {(new_gid == new_id).sum()}")

    random.seed(42)
    sample = random.sample(tech_ref_indices, min(40, len(tech_ref_indices)))
    print("\n=== 40 Random Tech & Reference examples ===")
    for i in sample:
        r = df.iloc[i]
        subjects = list(r['subjects']) if hasattr(r['subjects'], '__iter__') else []
        print(f"  {r['title'][:55]} by {r['author'][:40]} | subjects={subjects[:5]}")

    remaining_other = np.where(new_gid == other_id)[0]
    sample_other = random.sample(list(remaining_other), min(20, len(remaining_other)))
    print("\n=== 20 books left in Other ===")
    for i in sample_other:
        r = df.iloc[i]
        subjects = list(r['subjects']) if hasattr(r['subjects'], '__iter__') else []
        print(f"  {r['title'][:55]} by {r['author'][:40]} | subjects={subjects[:5]}")

    new_gid.tofile(WEB_DIR / "meta" / "genre_id.bin")
    print(f"\nSaved genre_id.bin with new id {new_id}")

    gn = sorted(set(new_gid.tolist()))
    gn_names = []
    for gid_val in gn:
        if gid_val == new_id:
            gn_names.append("Technical & Reference")
        else:
            gn_names.append(genre_names[gid_val])

    g2i = {g: i for i, g in enumerate(gn_names)}

    GC = {
        "Business": "#808000", "Children's": "#f032e6", "Classics": "#ffe119",
        "Fantasy": "#f58231", "General Fiction": "#42d4f4", "Historical Fiction": "#9A6324",
        "Horror": "#911eb4", "Mystery & Thriller": "#3cb44b",
        "Non-fiction/Biography": "#469990", "Other": "#a9a9a9",
        "Poetry & Drama": "#fabed4", "Religion & Philosophy": "#dcbeff",
        "Romance": "#e6194B", "Sci-Fi": "#4363d8", "Science & Ideas": "#bfef45",
        "Self-Help": "#ffd8b1",
        "Technical & Reference": "#708090"
    }

    mj = {
        "genre_names": gn_names,
        "genre_ids": g2i,
        "genre_colors": {g: GC.get(g, "#888888") for g in gn_names},
        "num_books": len(df),
        "num_genres": len(gn_names),
        "num_coarse_clusters": 22,
        "num_fine_clusters": 200,
    }
    with open(WEB_DIR / "meta" / "meta.json", "w", encoding="utf-8") as f:
        json.dump(mj, f, indent=2, ensure_ascii=False)
    print(f"Saved meta.json with {len(gn_names)} genres")

    import hashlib, time
    print("\nRegenerating shards...")
    sd = WEB_DIR / "shards"
    i2r = {}
    
    old_neighbours_all = {}
    for sn in range(49):
        sp = sd / f"shard_{sn:03d}.json"
        try:
            with open(sp, encoding="utf-8") as f:
                old_shard = json.load(f)
            for e in old_shard:
                old_neighbours_all[e['id']] = e.get('neighbours', [])
        except:
            pass
    
    for si in range(0, len(df), 1000):
        sn = si // 1000
        sd_df = df.iloc[si:si+1000]
        sp = sd / f"shard_{sn:03d}.json"
        sd_data = []
        for _, r in sd_df.iterrows():
            wk = r['work_key']
            sj = list(r['subjects']) if hasattr(r['subjects'], '__iter__') else []
            if not isinstance(sj, list): sj = []
            sj = [str(s) for s in sj][:8]
            bl = str(r['description']) if pd.notna(r['description']) else ""
            bl = bl[:200]
            cid = r['cover_id'] if pd.notna(r['cover_id']) else None
            
            local_pos = si + list(sd_df.index).index(r.name) - si
            df_pos = df.index.get_loc(r.name)
            new_g_val = int(new_gid[df_pos])
            new_g_name = gn_names[new_g_val]
            
            sd_data.append({
                "id": wk, "title": r['title'], "author": r['author'],
                "genre": new_g_name, "blurb": bl, "subjects": sj,
                "cover_id": cid, "neighbours": old_neighbours_all.get(wk, [])
            })
        with open(sp, "w", encoding="utf-8") as f:
            json.dump(sd_data, f, ensure_ascii=False)
        for e in sd_data:
            i2r[e['id']] = si + sd_data.index(e)
        print(f"  Wrote {sp.name}")
    
    ip = WEB_DIR / "index.json"
    with open(ip, "w", encoding="utf-8") as f:
        json.dump(i2r, f, ensure_ascii=False)
    print("Saved index.json")

    h = hashlib.sha256()
    fi = {"files": {}, "total_size_mb": 0, "num_books": len(df)}
    for f_path in WEB_DIR.rglob("*"):
        if f_path.is_file():
            rel = f_path.relative_to(WEB_DIR)
            fi["files"][str(rel)] = f_path.stat().st_size
            fi["total_size_mb"] += f_path.stat().st_size / 1e6
            with open(f_path, "rb") as f:
                h.update(f.read())
    m = {
        "version": "v1", "content_hash": h.hexdigest(), "num_books": len(df),
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "files": fi["files"], "total_size_mb": round(fi["total_size_mb"], 2)
    }
    op = WEB_DIR / "manifest.json"
    with open(op, "w", encoding="utf-8") as f:
        json.dump(m, f, indent=2, ensure_ascii=False)
    print(f"Saved manifest.json (total_size_mb={m['total_size_mb']})")
    
    print("\n=== C3 DONE ===")