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

CLASSICS_SUBJECTS_EXACT = {"classic literature","classics"}
SELF_HELP_PHRASES = ["self-help","self help","self-improvement","self improvement","personal development","personal growth","conduct of life","success","motivation","motivational","self-esteem","habit"]
SELF_HELP_EXCLUDE = {"cooking","cookery","recipes","food","travel","tourism","vacation","nature","wildlife","gardening","science","physics","biology","chemistry","astronomy","geology"}
GENERIC_SUBJECTS = {"fiction","fiction, general","general","large type books","new york times bestseller","accessible book","protected daisy","juvenile fiction","juvenile literature","children's fiction","children's literature","english fiction","american fiction","british fiction","literature","fiction in english","novel","novels"}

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

def is_latin_script(s):
    for c in s:
        if c.isalpha():
            try:
                if 'LATIN' not in unicodedata.name(c):
                    return False
            except ValueError:
                return False
    return True

def assign_genre(subjects, title, author):
    """Assign genre using exact subject matches only. No author-based fallback for Classics."""
    sl = [s.lower() for s in subjects]
    ss = " | ".join(sl)
    is_c = any(k in ss for k in {
        "children","juvenile","picture book","children's","juvenile fiction",
        "children's fiction","children's literature","juvenile literature"})

    for s in sl:
        if s in CLASSICS_SUBJECTS_EXACT:
            return "Classics", is_c

    for phrase in SELF_HELP_PHRASES:
        if phrase in sl:
            excluded = any(s in SELF_HELP_EXCLUDE for s in sl)
            if not excluded:
                return "Self-Help", is_c

    GB = [
        (["children","juvenile","picture book","children's","juvenile fiction","children's fiction"],"Children's"),
        (["biography","autobiography","memoir","memoirs"],"Non-fiction/Biography"),
        (["poetry","poem","poetic","drama","play","plays","theater","theatre"],"Poetry & Drama"),
        (["religion","christianity","christian","bible","theology","spiritual","spirituality","islam","judaism","buddhism","hinduism"],"Religion & Philosophy"),
        (["business","management","economics","finance","accounting","marketing","entrepreneur"],"Business"),
        (["fantasy"],"Fantasy"), (["science fiction","sci-fi"],"Sci-Fi"),
        (["mystery","thriller","detective","crime"],"Mystery & Thriller"),
        (["romance","love story"],"Romance"),
        (["historical fiction","history"],"Historical Fiction"),
        (["literary fiction","literature"],"General Fiction"),
    ]
    for kws, g in GB:
        for kw in kws:
            if any(kw == s or kw in s for s in sl):
                return g, is_c
    return "Other", is_c


def align_embeddings_to_df(embs_all, all_ids_all, df):
    i2idx = {w: i for i, w in enumerate(all_ids_all)}
    emb_rows = []
    filtered_ids = []
    for _, r in df.iterrows():
        wk = r['work_key']
        ei = i2idx.get(wk)
        if ei is not None:
            emb_rows.append(ei)
            filtered_ids.append(wk)
    emb_subset = embs_all[emb_rows].astype(np.float32)
    return emb_subset, filtered_ids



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

    def label_cluster(books_df, mask, cluster_size):
        subj_counts = {}
        for _, r in books_df.iterrows():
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

        min_count_a = max(5, int(0.03 * cluster_size))
        scored = []
        for s, cfreq in subj_counts.items():
            if cfreq < min_count_a: continue
            gfreq = global_counts.get(s, 1)
            lift = cfreq / gfreq
            score = lift * cfreq
            scored.append((score, s, cfreq))
        scored.sort(reverse=True)
        top_terms = [s for _, s, _ in scored[:3]]
        if top_terms:
            return top_terms

        min_count_b = max(3, int(0.01 * cluster_size))
        scored = []
        for s, cfreq in subj_counts.items():
            if cfreq < min_count_b: continue
            gfreq = global_counts.get(s, 1)
            lift = cfreq / gfreq
            score = lift * cfreq
            scored.append((score, s, cfreq))
        scored.sort(reverse=True)
        top_terms = [s for _, s, _ in scored[:3]]
        if top_terms:
            return top_terms

        genre_counter = Counter(books_df['genre'].dropna())
        top_genre = genre_counter.most_common(1)[0][0] if genre_counter else "Other"
        scored2 = []
        for s, cfreq in subj_counts.items():
            gfreq = global_counts.get(s, 1)
            lift = cfreq / gfreq
            score = lift * cfreq
            scored2.append((score, s, cfreq))
        scored2.sort(reverse=True)
        top_subjects = [s for _, s, _ in scored2[:2]]
        result = [top_genre] + top_subjects
        while len(result) < 3:
            result.append(top_genre)
        return result[:3]

    coarse_out = {}
    coarse_examples = {}
    coarse_centroids_2d = {}
    unique_coarse = sorted(set(coarse_labels_arr))
    for cc in unique_coarse:
        mask = coarse_labels_arr == cc
        cc_books = df[mask]
        cluster_size = int(mask.sum())
        top_terms = label_cluster(cc_books, mask, cluster_size)
        coarse_out[str(cc)] = top_terms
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
        cluster_size = int(mask.sum())
        top_terms = label_cluster(fc_books, mask, cluster_size)
        fine_out[str(fc)] = top_terms
        fine_examples[str(fc)] = fc_books['title'].head(3).tolist()
        fc_coords = coords[mask]
        fine_centroids_2d[str(fc)] = [float(fc_coords[:, 0].mean()), float(fc_coords[:, 1].mean())]

    return {
        "fine_labels": fine_out,
        "coarse_labels": coarse_out,
        "fine_centroids_2d": fine_centroids_2d,
        "coarse_centroids_2d": coarse_centroids_2d,
        "fine_examples": fine_examples,
        "coarse_examples": coarse_examples,
    }

def load_intermediate() -> dict:
    with open(MODELS_DIR / "gate1_intermediate.pkl", "rb") as f:
        return pickle.load(f)

def load_embeddings():
    ED = config.DATA_DIR / "embeddings"
    with open(ED / "all_ids.json") as f: all_ids = json.load(f)
    cf = sorted(ED.glob("embeddings_*_chunk_*.npy"))
    return np.vstack([np.load(c).astype(np.float32) for c in cf]), all_ids

def export_coords(df, coords):
    p = WEB_DIR / "coords.f32"
    with open(p, "wb") as f:
        for i in range(len(df)):
            f.write(struct.pack("<ff", float(coords[i,0]), float(coords[i,1])))
    return p, p.stat().st_size


def export_meta(df, coarse_labels_arr, fine_labels_arr):
    md = WEB_DIR / "meta"; md.mkdir(exist_ok=True)
    gn = sorted(df['genre'].unique())
    g2i = {g:i for i,g in enumerate(gn)}
    gid = np.array([g2i[g] for g in df['genre']], dtype=np.uint8)
    cc = np.array(coarse_labels_arr, dtype=np.uint16)
    fc = np.array(fine_labels_arr, dtype=np.uint16)
    pop = np.array(df['popularity'].fillna(0).values, dtype=np.uint32)
    ic = np.array(df['is_childrens'].fillna(False).values, dtype=np.uint8)

    gid.tofile(md / "genre_id.bin")
    cc.tofile(md / "coarse_cluster.bin")
    fc.tofile(md / "fine_cluster.bin")
    pop.tofile(md / "popularity.bin")
    ic.tofile(md / "is_childrens.bin")

    GC = {"Fantasy":"#e8590c","Sci-Fi":"#1c7ed6","Mystery & Thriller":"#2f9e44","Romance":"#d6336c","Historical Fiction":"#9c36b5","General Fiction":"#f08c00","Horror":"#0c8599","Classics":"#c92a2a","Science & Ideas":"#5c940d","Self-Help":"#7048e8","Non-fiction/Biography":"#c92a2a","Children's":"#0c8599","Religion & Philosophy":"#7048e8","Poetry & Drama":"#d6336c","Business":"#5c940d","Other":"#888888"}
    mj = {
        "genre_names": gn,
        "genre_ids": g2i,
        "genre_colors": {g: GC.get(g, "#888888") for g in gn},
        "num_books": len(df),
        "num_genres": len(gn),
        "num_coarse_clusters": int(cc.max()) + 1,
        "num_fine_clusters": int(fc.max()) + 1,
    }
    with open(md / "meta.json", "w", encoding="utf-8") as f: json.dump(mj, f, indent=2, ensure_ascii=False)

    total = sum((md/f"{n}.bin").stat().st_size for n in ["genre_id","coarse_cluster","fine_cluster","popularity","is_childrens"]) + (md/"meta.json").stat().st_size
    print(f"  meta arrays: {total/1e6:.2f} MB", flush=True)
    return mj


def export_shards(df, neighbours_map):
    sd = WEB_DIR / "shards"; sd.mkdir(exist_ok=True)
    i2r = {}; sf = []
    row_by_wk = {r['work_key']: r for _, r in df.iterrows()}
    for si in range(0, len(df), SHARD_SIZE):
        sn = si // SHARD_SIZE
        sd_df = df.iloc[si:si+SHARD_SIZE]
        sp = sd / f"shard_{sn:03d}.json"
        sd_data = []
        for _, r in sd_df.iterrows():
            wk = r['work_key']; ns = neighbours_map.get(wk, {}).get('neighbours', [])
            sj = list(r['subjects']) if hasattr(r['subjects'],'__iter__') else []
            if not isinstance(sj, list): sj = []
            sj = [str(s) for s in sj][:8]
            bl = str(r['description']) if pd.notna(r['description']) else ""; bl = bl[:200]
            cid = r['cover_id'] if pd.notna(r['cover_id']) else None
            en = []
            for n in ns:
                nr = row_by_wk.get(n['id'])
                if nr is not None:
                    en.append({"id":nr['work_key'],"title":nr['title'],"author":nr['author'],"score":n['score']})
                else:
                    en.append(n)
            sd_data.append({"id":wk,"title":r['title'],"author":r['author'],"genre":r['genre'],"blurb":bl,"subjects":sj,"cover_id":cid,"neighbours":en})
        with open(sp,"w", encoding="utf-8") as f: json.dump(sd_data, f, ensure_ascii=False)
        for e in sd_data: i2r[e['id']] = si + sd_data.index(e)
        sf.append(sp.name)
    ip = WEB_DIR / "index.json"
    with open(ip,"w", encoding="utf-8") as f: json.dump(i2r, f, ensure_ascii=False)
    ts = sum((sd/f).stat().st_size for f in sf) + ip.stat().st_size
    print(f"  shards ({len(sf)} files): {ts/1e6:.2f} MB", flush=True)
    return {"shard_files":sf,"id_to_row":i2r}


def export_search_index(df):
    sd = WEB_DIR / "search"; sd.mkdir(exist_ok=True)
    pi = {}
    for _, r in df.iterrows():
        tx = (str(r['title'])+" "+str(r['author'])).lower()
        tx = strip_accents(tx)
        tx = re.sub(r"[^a-z0-9]", "", tx)
        pfx = tx[:2]
        if len(pfx)<2: continue
        if pfx not in pi: pi[pfx] = []
        pi[pfx].append({"id":r['work_key'],"title":r['title'],"author":r['author']})
    for pfx, en in pi.items():
        sp = sd / f"{pfx}.json"
        with open(sp,"w", encoding="utf-8") as f: json.dump(en, f, ensure_ascii=False)
    ts = sum(f.stat().st_size for f in sd.iterdir() if f.is_file())
    print(f"  search index ({len(pi)} prefixes): {ts/1e6:.2f} MB", flush=True)
    return str(sd)


def export_cluster_labels(li):
    p = WEB_DIR / "cluster_labels.json"
    with open(p,"w", encoding="utf-8") as f: json.dump(li, f, ensure_ascii=False)
    print(f"  cluster_labels.json: {p.stat().st_size/1e6:.2f} MB", flush=True)
    return p


def export_embeddings_q8(df, all_embs, all_ids):
    t0 = time.time()
    max_abs = float(np.max(np.abs(all_embs)))
    scale = max_abs / 127.0
    q = np.round(all_embs / scale).astype(np.int8)
    op = WEB_DIR / "embeddings_q8.bin"
    with open(op, "wb") as f:
        f.write(struct.pack("<f", scale))
        f.write(struct.pack("<ii", q.shape[0], q.shape[1]))
        q.tofile(f)
    ip = WEB_DIR / "embeddings_q8_ids.json"
    with open(ip, "w", encoding="utf-8") as f: json.dump(all_ids, f, ensure_ascii=False)
    print(f"  embeddings_q8.bin: {op.stat().st_size/1e6:.2f} MB ({time.time()-t0:.1f}s)", flush=True)
    print(f"  embeddings_q8_ids.json: {ip.stat().st_size/1e6:.2f} MB", flush=True)
    return op.stat().st_size, ip.stat().st_size


def export_manifest(fi):
    h = hashlib.sha256()
    for n in sorted(fi["files"].keys()):
        p = WEB_DIR / n
        if p.exists():
            with open(p, "rb") as f:
                h.update(f.read())
    content_hash = h.hexdigest()
    m = {"version":"v1","content_hash":content_hash,"num_books":fi["num_books"],"generated_at":time.strftime("%Y-%m-%d %H:%M:%S UTC",time.gmtime()),"files":fi["files"],"total_size_mb":round(fi["total_size_mb"],2)}
    op = WEB_DIR / "manifest.json"
    with open(op,"w", encoding="utf-8") as f: json.dump(m, f, indent=2, ensure_ascii=False)
    print(f"  manifest.json: written", flush=True)


index_map = {}


def check_alignment_percentile(df, embs, all_ids, coords, fine_labels_arr):
    import random
    print("\n" + "="*70)
    print("ALIGNMENT CHECK: raw embeddings vs exported coords (300 random books)")
    print("="*70)

    idx = faiss.IndexFlatIP(embs.shape[1])
    idx.add(embs.astype(np.float32))

    random.seed(42)
    indices = random.sample(range(len(df)), 300)

    percentile_ranks = []
    same_cluster_count = 0
    total_pairs = 0

    for emb_row in indices:
        wk = all_ids[emb_row]
        if wk not in index_map:
            continue
        shard_row = index_map[wk]

        query_emb = embs[emb_row:emb_row+1].astype(np.float32)
        scores, nbr_indices = idx.search(query_emb, 11)

        nbr_list = []
        for s, ni in zip(scores[0], nbr_indices[0]):
            if ni == emb_row or ni < 0: continue
            nbr_list.append(int(ni))
            if len(nbr_list) >= 10: break

        qx, qy = coords[shard_row, 0], coords[shard_row, 1]
        all_dists = np.sqrt((coords[:,0]-qx)**2 + (coords[:,1]-qy)**2)

        for nbr in nbr_list:
            nbr_wk = all_ids[nbr]
            if nbr_wk not in index_map: continue
            nbr_shard_row = index_map[nbr_wk]
            nbr_dist = all_dists[nbr_shard_row]

            mask = np.arange(len(all_dists)) != shard_row
            pct = np.sum(all_dists[mask] <= nbr_dist) / np.sum(mask)
            percentile_ranks.append(pct)

            if fine_labels_arr is not None:
                if int(fine_labels_arr[shard_row]) == int(fine_labels_arr[nbr_shard_row]):
                    same_cluster_count += 1
                total_pairs += 1

    percentile_ranks = np.array(percentile_ranks)
    median_pct = float(np.median(percentile_ranks)) * 100
    mean_pct = float(np.mean(percentile_ranks)) * 100
    same_cluster_pct = (same_cluster_count / total_pairs * 100) if total_pairs > 0 else 0

    print(f"  Total pairs: {total_pairs}")
    print(f"  Median percentile rank: {median_pct:.2f}%")
    print(f"  Mean percentile rank: {mean_pct:.2f}%")
    print(f"  Same fine cluster share: {same_cluster_pct:.2f}%")

    ok = median_pct < 5.0 and same_cluster_pct >= 25.0
    print(f"  Alignment CHECK: {'PASS' if ok else 'FAIL'}")
    if not ok:
        print(f"  *** ALIGNMENT FAILED - median={median_pct:.2f}% (need <5%), same-cluster={same_cluster_pct:.2f}% (need >=25%) ***")
        sys.exit(1)
    return ok


def main():
    import pandas as pd
    print("="*60); print("GATE 2 FIX: Export for web (proper alignment)"); print("="*60)
    data = load_intermediate()
    df = data["df"]; coords_old = data["coords"]
    coarse_labels_old = data["coarse_labels"]
    fine_labels_old = data["fine_labels"]
    print(f"Loaded {len(df)} books from intermediate", flush=True)
    df['genre'], df['is_childrens'] = zip(*df.apply(lambda r: assign_genre(list(r['subjects']) if hasattr(r['subjects'],'__iter__') else [], r['title'], r['author']), axis=1))

    embs_all, all_ids_all = load_embeddings()
    embs, all_ids = align_embeddings_to_df(embs_all, all_ids_all, df)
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

    print("Recomputing cluster labels (English-only, Latin script, lift scoring with fallback)...", flush=True)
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
        print(f"  {t1[:40]} ({wk1}) ~~ {t2[:40]} ({wk2}) cos={sc:.3f}", flush=True)

    fi = {"files":{},"total_size_mb":0,"num_books":len(df)}
    print("\n--- coords.f32 ---")
    p, s = export_coords(df, coords_2d); fi["files"]["coords.f32"]=s; fi["total_size_mb"]+=s/1e6
    print("\n--- meta arrays ---")
    mj = export_meta(df, coarse_labels_arr, fine_labels); md = WEB_DIR/"meta"
    for n in ["genre_id","coarse_cluster","fine_cluster","popularity","is_childrens"]:
        p = md/f"{n}.bin"; fi["files"][f"meta/{n}.bin"]=p.stat().st_size; fi["total_size_mb"]+=p.stat().st_size/1e6
    p = md/"meta.json"; fi["files"]["meta/meta.json"]=p.stat().st_size; fi["total_size_mb"]+=p.stat().st_size/1e6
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

    global index_map
    index_map = {}
    with open(WEB_DIR / "index.json", encoding="utf-8") as f:
        loaded_index = json.load(f)
    for wk, row in loaded_index.items():
        index_map[wk] = row

    print("\n--- alignment check ---")
    check_alignment_percentile(df, embs, all_ids, coords_2d, fine_labels)

    print("\n--- saving models ---")
    import joblib
    joblib.dump(reducer_2d, MODELS_DIR / "umap_2d.joblib")
    joblib.dump(kmeans, MODELS_DIR / "kmeans.joblib")
    models_manifest = {
        "umap_2d": "umap_2d.joblib",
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
if __name__ == "__main__":
    main()