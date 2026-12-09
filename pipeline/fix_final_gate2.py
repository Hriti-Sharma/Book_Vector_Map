"""Fix Gate 2: Export for web with proper alignment."""
from __future__ import annotations

import hashlib
import json
import pickle
import re
import struct
import time
import unicodedata
import zlib
from pathlib import Path
from typing import Dict, List

import faiss
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from sklearn.cluster import MiniBatchKMeans
import umap

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

MODELS_DIR = config.DATA_DIR / "models"
WEB_DIR = config.DATA_DIR / "web"
WEB_DIR.mkdir(parents=True, exist_ok=True)
SHARD_SIZE = 1000

def strip_accents(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


def norm_author_v2(a):
    if not a: return set()
    parts = [p.strip() for p in str(a).split(';')]
    out = []
    for p in parts:
        if ',' in p:
            pp = [x.strip() for x in p.split(',')]
            if len(pp) == 2: p = f"{pp[1]} {pp[0]}"
        p = p.lower()
        p = strip_accents(p)
        p = re.sub(r"[^a-z0-9\s]", "", p)
        p = re.sub(r"\s+", "", p)
        out.append(p)
    return set(out)


def norm_title_dedup(t):
    if not t: return ""
    t = str(t).lower()
    t = strip_accents(t)
    t = re.sub(r"\s*\([^)]*\)", "", t)
    for sep in [":", "\u2014", "\u2013", " - "]:
        t = t.split(sep)[0]
    t = re.sub(r"\s+(book|volume|vol\.?|part)\s*\d+.*$", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s+#\d+.*$", "", t)
    for ew in ["abridged","illustrated","annotated","large print","movie tie-in","a novel","adaptation","edition"]:
        t = re.sub(r"\s+" + re.escape(ew) + r"\s*$", "", t, flags=re.IGNORECASE)
    t = re.sub(r"^(the|a|an)\s+", "", t)
    t = re.sub(r"[^a-z0-9\s]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def titles_exact_match(t1, t2):
    n1 = norm_title_dedup(t1)
    n2 = norm_title_dedup(t2)
    if not n1 or not n2: return False
    return n1 == n2


CHILDRENS_SUBJECTS_EXACT = {
    "children", "juvenile", "picture book", "children's", "juvenile fiction",
    "children's fiction", "children's literature", "juvenile literature"}
CLASSICS_SUBJECTS_EXACT_NEW = {"classic literature", "classics"}
FICTION_SUBJECTS = {"fiction", "fiction, general", "novel", "novels", "literature",
                    "literary fiction", "english fiction", "american fiction",
                    "british fiction", "fiction in english"}
TECHNICAL_TERMS = ["computer", "computers", "computing", "programming", "software",
                   "engineering", "technology", "technical", "reference",
                   "information technology", "computer science", "networking",
                   "database", "statistics", "logic"]
TECHNICAL_RE = re.compile(r"\b(" + "|".join(re.escape(t) for t in TECHNICAL_TERMS) + r")\b")

TOPICAL_GENRES = [
    ("Fantasy", ["fantasy"]),
    ("Sci-Fi", ["science fiction", "sci-fi"]),
    ("Mystery & Thriller", ["mystery", "thriller", "detective", "crime"]),
    ("Romance", ["romance", "love story"]),
    ("Historical Fiction", ["historical fiction", "history"]),
    ("Horror", ["horror", "gothic"]),
    ("Science & Ideas", ["science", "philosophy", "psychology", "physics", "biology", "mathematics"]),
    ("Self-Help", ["self-help", "self help", "personal growth", "self-improvement", "motivational", "habit", "success"]),
    ("Business", ["business", "management", "economics", "finance", "accounting", "marketing", "entrepreneur"]),
    ("Non-fiction/Biography", ["biography", "autobiography", "memoir", "memoirs"]),
    ("Poetry & Drama", ["poetry", "poem", "poetic", "drama", "play", "plays", "theater", "theatre"]),
    ("Religion & Philosophy", ["religion", "christianity", "christian", "bible", "theology", "spiritual", "spirituality", "islam", "judaism", "buddhism", "hinduism"]),
]

def assign_genre(subjects, title, author, year):
    sl = [s.lower() for s in subjects]
    ss = " | ".join(sl)
    is_c = any(k in ss for k in CHILDRENS_SUBJECTS_EXACT)
    # (1) topical genres
    for genre, kws in TOPICAL_GENRES:
        for kw in kws:
            if any(kw in s for s in sl):
                return genre, is_c
    # (2) Children's if the is_childrens flag is true
    if is_c:
        return "Children's", is_c
    # (3) Classics (exact subjects "classic literature"/"classics")
    if any(s in CLASSICS_SUBJECTS_EXACT_NEW for s in sl):
        return "Classics", is_c
    # (4) General Fiction
    if any(s in FICTION_SUBJECTS for s in sl):
        return "General Fiction", is_c
    # (5) Technical & Reference (Other only, whole-word/whole-phrase subject matching)
    if TECHNICAL_RE.search(ss):
        return "Technical & Reference", is_c
    # (6) Other
    return "Other", is_c
def load_intermediate() -> dict:
    with open(MODELS_DIR / "gate1_intermediate.pkl", "rb") as f:
        return pickle.load(f)


def load_embeddings():
    ED = config.DATA_DIR / "embeddings"
    with open(ED / "all_ids.json") as f: all_ids = json.load(f)
    cf = sorted(ED.glob("embeddings_*_chunk_*.npy"))
    return np.vstack([np.load(c).astype(np.float32) for c in cf]), all_ids


def align_embeddings_to_df(embs_all, all_ids_all, df):
    i2idx = {w: i for i, w in enumerate(all_ids_all)}
    emb_rows = []
    filtered_ids = []
    for _, r in df.iterrows():
        wk = r['work_key']
        ei = i2idx.get(wk)
        if ei is not None:
def compute_cluster_labels(df, coarse_labels_arr, fine_labels_arr, coords):
    from collections import Counter

    global_counts = {}
    for _, r in df.iterrows():
        subjects = r['subjects']
        if subjects is None: continue
        try:
            subj_list = list(subjects) if hasattr(subjects, '__iter__') and not isinstance(subjects, str) else [subjects] if subjects else []
        except (ValueError, TypeError):
            subj_list = []
        for s in subj_list:
            s_lower = s.lower().strip()
            if s_lower and is_latin_script(s_lower):
                global_counts[s_lower] = global_counts.get(s_lower, 0) + 1

    coarse_out = {}
    coarse_examples = {}
    coarse_centroids_2d = {}
    unique_coarse = sorted(set(coarse_labels_arr))
    for cc in unique_coarse:
        mask = coarse_labels_arr == cc
        cc_books = df[mask]
        subj_counts = {}
        for _, r in cc_books.iterrows():
            subjects = r['subjects']
            if subjects is None: continue
            try:
                subj_list = list(subjects) if hasattr(subjects, '__iter__') and not isinstance(subjects, str) else [subjects] if subjects else []
            except (ValueError, TypeError):
                subj_list = []
            for s in subj_list:
                s_lower = s.lower().strip()
                if s_lower and is_latin_script(s_lower) and s_lower not in GENERIC_SUBJECTS:
                    subj_counts[s_lower] = subj_counts.get(s_lower, 0) + 1

        cluster_size = int(mask.sum())
        min_count = max(5, int(0.03 * cluster_size))

        scored = []
        for s, cfreq in subj_counts.items():
            if cfreq < min_count: continue
            gfreq = global_counts.get(s, 1)
            lift = cfreq / gfreq
            score = lift * cfreq
            scored.append((score, s, cfreq))

        scored.sort(reverse=True)
        top_terms = [s for _, s, _ in scored[:3]]
        coarse_out[str(cc)] = top_terms if top_terms else ["untitled"]
        coarse_examples[str(cc)] = cc_books['title'].head(5).tolist()
        cc_coords = coords[mask]
        coarse_centroids_2d[str(cc)] = [float(cc_coords[:, 0].mean()), float(cc_coords[:, 1].mean())]

    fine_out = {}
    fine_examples = {}
    fine_centroids_2d = {}
    unique_fine = sorted(set(fine_labels_arr))
    for fc in unique_fine:
        mask = fine_labels_arr == fc
        fc_books = df[mask]
        subj_counts = {}
        for _, r in fc_books.iterrows():
            subjects = r['subjects']
            if subjects is None: continue
            try:
                subj_list = list(subjects) if hasattr(subjects, '__iter__') and not isinstance(subjects, str) else [subjects] if subjects else []
            except (ValueError, TypeError):
                subj_list = []
            for s in subj_list:
                s_lower = s.lower().strip()
                if s_lower and is_latin_script(s_lower) and s_lower not in GENERIC_SUBJECTS:
                    subj_counts[s_lower] = subj_counts.get(s_lower, 0) + 1

        cluster_size = int(mask.sum())
        min_count = max(5, int(0.03 * cluster_size))

        scored = []
        for s, cfreq in subj_counts.items():
            if cfreq < min_count: continue
            gfreq = global_counts.get(s, 1)
            lift = cfreq / gfreq
            score = lift * cfreq
            scored.append((score, s, cfreq))

        scored.sort(reverse=True)
        top_terms = [s for _, s, _ in scored[:3]]
        fine_out[str(fc)] = top_terms if top_terms else ["untitled"]
        fine_examples[str(fc)] = fc_books['title'].head(3).tolist()
        fc_coords = coords[mask]
def main():
    import pandas as pd
    print("="*60); print("GATE 2 FIX: Export for web (proper alignment)"); print("="*60)
    data = load_intermediate()
    df = data["df"]; coords_old = data["coords"]
    coarse_labels_old = data["coarse_labels"]
    fine_labels_old = data["fine_labels"]
    print(f"Loaded {len(df)} books from intermediate", flush=True)
    df['genre'], df['is_childrens'] = zip(*df.apply(lambda r: assign_genre(list(r['subjects']) if hasattr(r['subjects'],'__iter__') else [], r['title'], r['author'], r['year']), axis=1))

    embs_all, all_ids_all = load_embeddings()
    embs, all_ids, emb_rows = align_embeddings_to_df(embs_all, all_ids_all, df)
    print(f"Embeddings filtered to {len(all_ids)} rows matching {len(df)} books", flush=True)

    coords = coords_old
    coarse_labels_arr = coarse_labels_old
    fine_labels_arr = fine_labels_old
    print(f"Coords/labels already in DataFrame order", flush=True)

    print("Running UMAP 2D...", flush=True)
    t0 = time.time()
    reducer_2d = umap.UMAP(n_components=2, metric="cosine", n_neighbors=15, min_dist=0.1, random_state=42)
    coords_2d = reducer_2d.fit_transform(embs).astype(np.float32)
    print(f"  UMAP 2D done in {time.time()-t0:.1f}s", flush=True)

    print("Running KMeans clustering on embeddings...", flush=True)
    t0 = time.time()
    n_clusters = 200
    kmeans = MiniBatchKMeans(n_clusters=n_clusters, random_state=42, n_init=10, batch_size=1000, max_iter=100)
    fine_labels = kmeans.fit_predict(embs)
    n_fine = len(set(fine_labels))
    print(f"  KMeans done in {time.time()-t0:.1f}s: {n_fine} fine clusters", flush=True)

    print("Computing coarse clusters...", flush=True)
    unique_fine = sorted(set(fine_labels))
    fine_centroids = []
    for c in unique_fine:
        mask = fine_labels == c
        fine_centroids.append(embs[mask].mean(axis=0))
    fine_centroids = np.array(fine_centroids)
    n_coarse = min(25, max(5, len(unique_fine) // 5))
    kmeans_coarse = MiniBatchKMeans(n_clusters=n_coarse, random_state=42, n_init=10, batch_size=100, max_iter=100)
    coarse_labels_kmeans = kmeans_coarse.fit_predict(fine_centroids)
    fine_to_coarse = {c: int(coarse_labels_kmeans[i]) for i, c in enumerate(unique_fine)}
    coarse_labels_arr = np.array([fine_to_coarse[c] for c in fine_labels])

    print("Recomputing cluster labels (English-only, Latin script, lift scoring)...", flush=True)
    li = compute_cluster_labels(df, coarse_labels_arr, fine_labels, coords_2d)

    print("Building FAISS index and computing neighbours...", flush=True)
    t0 = time.time()
    idx = faiss.IndexFlatIP(embs.shape[1])
    idx.add(embs.astype(np.float32))
    S, IX = idx.search(embs.astype(np.float32), 21)
    print(f"  FAISS done in {time.time()-t0:.1f}s", flush=True)

    i2idx = {w:i for i,w in enumerate(all_ids)}
    row_by_wk = {r['work_key']: r for _, r in df.iterrows()}
    neighbours_map = {}
    removed = []
    for i, r in df.iterrows():
        wk = r['work_key']; ii = i2idx.get(wk)
        if ii is None: continue
        kept = []
        for sc, xi in zip(S[i], IX[i]):
            if xi==ii or xi<0: continue
            nwk = all_ids[xi]
            nr = row_by_wk.get(nwk)
            if nr is None: continue
            if titles_exact_match(r['title'], nr['title']) and (norm_author_v2(r['author']) & norm_author_v2(nr['author'])):
                removed.append((r['work_key'], r['title'], nwk, nr['title'], float(sc)))
            else:
                kept.append({"id":nwk,"title":nr['title'],"author":nr['author'],"score":float(sc)})
        neighbours_map[wk] = {"id":wk,"neighbours":kept[:8]}
    print(f"Removed {len(removed)} near-duplicate pairs", flush=True)
    for wk1,t1,wk2,t2,sc in removed[:20]:
    fi = {"files":{},"total_size_mb":0,"num_books":len(df)}
    print("\n--- coords.f32 ---")
    p, s = export_coords(df, coords_2d); fi["files"]["coords.f32"]=s; fi["total_size_mb"]+=s/1e6
    print("\n--- meta arrays ---")
    mj = export_meta(df, coarse_labels_arr, fine_labels); md = WEB_DIR/"meta"
    for n in ["genre_id","coarse_cluster","fine_cluster","year","popularity","is_childrens"]:
        p = md/f"{n}.bin"; fi["files"][f"meta/{n}.bin"]=p.stat().st_size; fi["total_size_mb"]+=p.stat().st_size/1e6
    p = md/"meta.json"; fi["files"][f"meta/meta.json"]=p.stat().st_size; fi["total_size_mb"]+=p.stat().st_size/1e6
    print("\n--- detail shards ---")
    sh = export_shards(df, neighbours_map); sd = WEB_DIR/"shards"
    for f in sh["shard_files"]:
        p = sd/f; fi["files"][f"shards/{f}"]=p.stat().st_size; fi["total_size_mb"]+=p.stat().st_size/1e6
    p = WEB_DIR/"index.json"; fi["files"]["index.json"]=p.stat().st_size; fi["total_size_mb"]+=p.stat().st_size/1e6
    print("\n--- search index ---")
    sd2 = export_search_index(df)
    for f in Path(sd2).iterdir():
        if f.is_file():
            fi["files"][f"search/{f.name}"]=f.stat().st_size; fi["total_size_mb"]+=f.stat().st_size/1e6
    print("\n--- cluster labels ---")
    p = export_cluster_labels(li); fi["files"]["cluster_labels.json"]=p.stat().st_size; fi["total_size_mb"]+=p.stat().st_size/1e6
    print("\n--- quantised embeddings ---")
    p_bin, s_ids = export_embeddings_q8(df, embs, all_ids); fi["files"]["embeddings_q8.bin"]=p_bin; fi["total_size_mb"]+=p_bin/1e6
    p = WEB_DIR/"embeddings_q8_ids.json"; fi["files"]["embeddings_q8_ids.json"]=p.stat().st_size; fi["total_size_mb"]+=p.stat().st_size/1e6
    print("\n--- manifest ---")
    export_manifest(fi)
    print("\n--- saving models ---")
    import joblib
    joblib.dump(reducer_2d, MODELS_DIR / "umap_2d.joblib")
    joblib.dump(reducer_10d, MODELS_DIR / "umap_10d.joblib")
    joblib.dump(kmeans, MODELS_DIR / "kmeans.joblib")
    models_manifest = {
        "umap_2d": "umap_2d.joblib",
        "umap_10d": "umap_10d.joblib",
        "clustering": "kmeans.joblib",
        "num_books": len(df),
        "num_coarse_clusters": int(n_coarse),
        "num_fine_clusters": int(n_fine),
        "embedding_dim": int(embs.shape[1]),
    }
    with open(MODELS_DIR / "MANIFEST.json", "w") as f: json.dump(models_manifest, f, indent=2)
    print(f"  Models and MANIFEST.json saved to {MODELS_DIR}", flush=True)

    np.save(MODELS_DIR / "fine_labels_kmeans.npy", fine_labels)
    print(f"  Fine labels saved to {MODELS_DIR / 'fine_labels_kmeans.npy'}", flush=True)

    print(f"\n{'='*60}\nGATE 2 COMPLETE\n{'='*60}")
    print(f"Total books: {len(df)}")
    print(f"Total output size: {fi['total_size_mb']:.2f} MB")
    print(f"Output directory: {WEB_DIR}")
    print("\nFile sizes:")
    for n, s in sorted(fi["files"].items(), key=lambda x:-x[1]):
        print(f"  {n}: {s/1e6:.2f} MB")
    print("\nGzipped sizes (top files):")
    for n, s in sorted(fi["files"].items(), key=lambda x:-x[1])[:10]:
        p = WEB_DIR / n
        if p.exists():
            with open(p,"rb") as f_in: d = f_in.read()
            gz = len(zlib.compress(d, 9))
            print(f"  {n}: {gz/1e6:.2f} MB gzipped ({100*gz/s:.1f}% of raw)")

        print(f"  {t1[:40]} ({wk1}) ~~ {t2[:40]} ({wk2}) cos={sc:.3f}", flush=True)

    f1 = df[df['work_key'].isin([wk for wk in df['work_key'] if 'foundation' in wk.lower()])]
    print(f"Foundation books: {list(f1['work_key'])}", flush=True)
    for wk in f1['work_key']:
        if wk in neighbours_map:
            nbs = neighbours_map[wk]['neighbours']
            print(f"  {wk}: {[n['id'] for n in nbs[:5]]}", flush=True)

    fi = {"files":{},"total_size_mb":0,"num_books":len(df)}

        fine_centroids_2d[str(fc)] = [float(fc_coords[:, 0].mean()), float(fc_coords[:, 1].mean())]

    return {
        "fine_labels": fine_out,
        "coarse_labels": coarse_out,
        "fine_centroids_2d": fine_centroids_2d,
        "coarse_centroids_2d": coarse_centroids_2d,
        "fine_examples": fine_examples,
        "coarse_examples": coarse_examples,
    }

            emb_rows.append(ei)
            filtered_ids.append(wk)
    emb_subset = embs_all[emb_rows].astype(np.float32)
    return emb_subset, filtered_ids


def is_latin_script(s):
    for c in s:
        if c.isalpha():
            try:
                if 'LATIN' not in unicodedata.name(c):
                    return False
            except ValueError:
                return False
    return True

CLASSICS_SUBJECTS_EXACT = {"classic literature","classic","classics","canon","literary canon"}
SELF_HELP_PHRASES = ["self-help","self help","self-improvement","self improvement","personal development","personal growth","conduct of life","success","motivation","motivational","self-esteem","habit"]
SELF_HELP_EXCLUDE = {"cooking","cookery","recipes","food","travel","tourism","vacation","nature","wildlife","gardening","science","physics","biology","chemistry","astronomy","geology"}
GENERIC_SUBJECTS = {"fiction","fiction, general","general","large type books","new york times bestseller","accessible book","protected daisy","juvenile fiction","juvenile literature","children's fiction","children's literature","english fiction","american fiction","british fiction","literature","fiction in english","novel","novels"}
