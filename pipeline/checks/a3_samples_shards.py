"""A3 part 2: Regenerate shards, print samples."""
import json, pickle, re, unicodedata
from collections import Counter
from pathlib import Path
import numpy as np
import random
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config
import pandas as pd

MODELS_DIR = config.DATA_DIR / "models"
WEB_DIR = config.DATA_DIR / "web"

CLASSICS_SUBJECTS_EXACT = {"classic literature", "classics"}

SELF_HELP_PHRASES = ["self-help","self help","self-improvement","self improvement","personal development","personal growth","conduct of life","success","motivation","motivational","self-esteem","habit"]
SELF_HELP_EXCLUDE = {"cooking","cookery","recipes","food","travel","tourism","vacation","nature","wildlife","gardening","science","physics","biology","chemistry","astronomy","geology"}

TOPICAL_GENRES = [
    (["fantasy"], "Fantasy"),
    (["science fiction","sci-fi"], "Sci-Fi"),
    (["mystery","thriller","detective","crime"], "Mystery & Thriller"),
    (["romance","love story"], "Romance"),
    (["horror","gothic"], "Horror"),
    (["historical fiction","history"], "Historical Fiction"),
    (["poetry","poem","poetic","drama","play","plays","theater","theatre"], "Poetry & Drama"),
    (["religion","christianity","christian","bible","theology","spiritual","spirituality","islam","judaism","buddhism","hinduism"], "Religion & Philosophy"),
    (["business","management","economics","finance","accounting","marketing","entrepreneur"], "Business"),
    (["science","philosophy","psychology","physics","biology","mathematics"], "Science & Ideas"),
    (["biography","autobiography","memoir","memoirs"], "Non-fiction/Biography"),
    (["self-help","self help","self-improvement","self improvement","personal development","personal growth","conduct of life","success","motivation","motivational","self-esteem","habit"], "Self-Help"),
]

CHILDREN_KEYWORDS = ["children","juvenile","picture book","children's","juvenile fiction","children's fiction","children's literature","juvenile literature"]
FICTION_KEYWORDS = ["fiction","fiction, general","novel","novels","literature","literary fiction"]

def assign_genre(subjects, title, author):
    sl = [s.lower() for s in subjects]
    ss = " | ".join(sl)
    for kws, g in TOPICAL_GENRES:
        if g == "Self-Help":
            for phrase in SELF_HELP_PHRASES:
                if phrase in sl:
                    if not any(s in SELF_HELP_EXCLUDE for s in sl):
                        return g, False
        else:
            for kw in kws:
                if any(kw == s or kw in s for s in sl):
                    return g, False
    for s in sl:
        if s in CLASSICS_SUBJECTS_EXACT:
            return "Classics", False
    for kw in FICTION_KEYWORDS:
        if any(kw == s or kw in s for s in sl):
            return "General Fiction", False
    is_c = any(k in ss for k in CHILDREN_KEYWORDS)
    if is_c:
        return "Children's", True
    return "Other", False

if __name__ == "__main__":
    import pickle
    data = pickle.load(open(MODELS_DIR / "gate1_intermediate.pkl", "rb"))
    df = data["df"]
    
    gid_new = np.fromfile(WEB_DIR / "meta" / "genre_id.bin", dtype=np.uint8)
    with open(WEB_DIR / "meta" / "meta.json", encoding="utf-8") as f:
        meta_new = json.load(f)
    genre_names_new = meta_new['genre_names']
    
    df['final_genre'] = [genre_names_new[g] for g in gid_new]

    # === Regenerate shards ===
    print("=== Regenerating shards ===")
    sd = WEB_DIR / "shards"
    i2r = {}
    for si in range(0, len(df), 1000):
        sn = si // 1000
        sd_df = df.iloc[si:si+1000]
        sp = sd / f"shard_{sn:03d}.json"
        sd_data = []
        old_neighbours = {}
        try:
            with open(sp, encoding="utf-8") as f:
                old_shard = json.load(f)
            for e in old_shard:
                old_neighbours[e['id']] = e.get('neighbours', [])
        except:
            pass
        for _, r in sd_df.iterrows():
            wk = r['work_key']
            sj = list(r['subjects']) if hasattr(r['subjects'], '__iter__') else []
            if not isinstance(sj, list): sj = []
            sj = [str(s) for s in sj][:8]
            bl = str(r['description']) if pd.notna(r['description']) else ""
            bl = bl[:200]
            cid = r['cover_id'] if pd.notna(r['cover_id']) else None
            sd_data.append({
                "id": wk, "title": r['title'], "author": r['author'],
                "genre": r['final_genre'], "blurb": bl, "subjects": sj,
                "cover_id": cid, "neighbours": old_neighbours.get(wk, [])
            })
        with open(sp, "w", encoding="utf-8") as f:
            json.dump(sd_data, f, ensure_ascii=False)
        for e in sd_data:
            i2r[e['id']] = si + sd_data.index(e)
        print(f"  Wrote {sp.name} ({len(sd_data)} entries)")
    ip = WEB_DIR / "index.json"
    with open(ip, "w", encoding="utf-8") as f:
        json.dump(i2r, f, ensure_ascii=False)
    print("  Wrote index.json")

    # === Samples ===
    print("\n=== 30 Random Classics with matched subject ===")
    classics_mask = df['final_genre'] == 'Classics'
    classics_df = df[classics_mask]
    sample_c = classics_df.sample(n=min(30, len(classics_df)), random_state=42)
    for _, r in sample_c.iterrows():
        subjects = list(r['subjects']) if hasattr(r['subjects'], '__iter__') else []
        sl = [s.lower() for s in subjects]
        matched = [s for s in sl if s in CLASSICS_SUBJECTS_EXACT]
        print(f"  {r['title'][:50]} by {r['author'][:35]} | matched={matched}")

    print("\n=== 30 Random Self-Help ===")
    sh_mask = df['final_genre'] == 'Self-Help'
    sh_df = df[sh_mask]
    sample_sh = sh_df.sample(n=min(30, len(sh_df)), random_state=42)
    for _, r in sample_sh.iterrows():
        subjects = list(r['subjects']) if hasattr(r['subjects'], '__iter__') else []
        print(f"  {r['title'][:50]} by {r['author'][:35]} | subjects={subjects[:3]}")

    print("\n=== 30 Random Other with subjects ===")
    o_mask = df['final_genre'] == 'Other'
    o_df = df[o_mask]
    sample_o = o_df.sample(n=min(30, len(o_df)), random_state=42)
    for _, r in sample_o.iterrows():
        subjects = list(r['subjects']) if hasattr(r['subjects'], '__iter__') else []
        print(f"  {r['title'][:50]} by {r['author'][:35]} | subjects={subjects[:5]}")

    print("\n=== DONE ===")