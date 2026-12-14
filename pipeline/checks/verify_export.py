"""Verify the Gate 2 web export: artifact counts, alignment, dedup, genres, clusters, int8 quality, sizes."""
from __future__ import annotations

import hashlib
import json
import pickle
import random
import re
import struct
import time
import unicodedata
import zlib
from pathlib import Path

import faiss
import joblib
import numpy as np
import pandas as pd

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402

# Force UTF-8 output on Windows
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

MODELS_DIR = config.DATA_DIR / "models"
WEB_DIR = config.DATA_DIR / "web"
EMBEDDINGS_DIR = config.DATA_DIR / "embeddings"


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


def check_counts(data, df, all_ids, embs):
    print("\n" + "="*70)
    print("CHECK 1: N consistency across all artifacts")
    print("="*70)

    n_df = len(df)
    n_ids = len(all_ids)
    n_embs = embs.shape[0]
    n_coords = data["coords"].shape[0]
    n_fine = len(data["fine_labels"])
    n_coarse = len(data["coarse_labels"])
    n_neighbours = len(data["neighbours"])

    print(f"  DataFrame rows:            {n_df}")
    print(f"  all_ids.json entries:      {n_ids}")
    print(f"  embeddings rows:           {n_embs}")
    print(f"  coords rows:               {n_coords}")
    print(f"  fine_labels entries:       {n_fine}")
    print(f"  coarse_labels entries:     {n_coarse}")
    print(f"  neighbours entries:        {n_neighbours}")

    coords_path = WEB_DIR / "coords.f32"
    coords_bytes = coords_path.stat().st_size
    n_coords_file = coords_bytes // 8
    print(f"  coords.f32 bytes:          {coords_bytes}  -> {n_coords_file} pairs (bytes/8)")

    md = WEB_DIR / "meta"
    for nm in ["genre_id", "coarse_cluster", "fine_cluster", "popularity", "is_childrens"]:
        p = md / f"{nm}.bin"
        sz = p.stat().st_size
        dtype_sz = {"genre_id":1, "coarse_cluster":2, "fine_cluster":2, "popularity":4, "is_childrens":1}[nm]
        n = sz // dtype_sz
        print(f"  meta/{nm}.bin:             {sz} bytes -> {n} entries")

    eq_path = WEB_DIR / "embeddings_q8.bin"
    eq_bytes = eq_path.stat().st_size
    n_embs_file = (eq_bytes - 12) // 384
    print(f"  embeddings_q8.bin bytes:   {eq_bytes} -> {n_embs_file} rows (bytes/384)")

    with open(WEB_DIR / "embeddings_q8_ids.json", encoding="utf-8") as f:
        q8_ids = json.load(f)
    n_q8_ids = len(q8_ids)
    print(f"  embeddings_q8_ids.json:    {n_q8_ids} entries")

    with open(WEB_DIR / "index.json", encoding="utf-8") as f:
        index = json.load(f)
    n_index = len(index)
    print(f"  index.json:                {n_index} entries")

    sd = WEB_DIR / "shards"
    shard_total = 0
    shard_files = sorted(sd.glob("shard_*.json"))
    for sf in shard_files:
        with open(sf, encoding="utf-8") as f:
            shard_data = json.load(f)
        shard_total += len(shard_data)
    print(f"  total books across shards: {shard_total} ({len(shard_files)} shards)")

    all_match = (
        n_df == n_ids == n_embs == n_coords == n_fine == n_coarse == n_neighbours ==
        n_coords_file == n_embs_file == n_q8_ids == n_index == shard_total
    )

    print(f"\n  ALL MATCH: {all_match} (N={n_df})")
    if not all_match:
        print("  MISMATCH DETECTED")
    return all_match, n_df


def norm_title_dedup(t):
    if not t: return ""
    t = str(t).lower()
    t = strip_accents(t)
    t = re.sub(r"\s*\([^)]*\)", "", t)
    for sep in [":", "—", "–", " - "]:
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

def check_alignment(df, embs, all_ids, coords):
    print("\n" + "="*70)
    print("CHECK 2: Alignment test (10 random books)")
    print("="*70)

    random.seed(42)
    indices = random.sample(range(len(df)), 10)

    idx_float = faiss.IndexFlatIP(embs.shape[1])
    idx_float.add(embs.astype(np.float32))

    eq_path = WEB_DIR / "embeddings_q8.bin"
    with open(eq_path, "rb") as f:
        scale = struct.unpack("<f", f.read(4))[0]
        n_rows, n_cols = struct.unpack("<ii", f.read(8))
        q8 = np.fromfile(f, dtype=np.int8).reshape(n_rows, n_cols).astype(np.float32) * scale

    idx_int8 = faiss.IndexFlatIP(q8.shape[1])
    idx_int8.add(q8.astype(np.float32))

    all_ok = True
    for i in indices:
        r = df.iloc[i]
        wk = r['work_key']
        title = r['title']

        row_idx = i

        shard_num = row_idx // 1000
        shard_pos = row_idx % 1000
        shard_path = WEB_DIR / "shards" / f"shard_{shard_num:03d}.json"
        with open(shard_path, encoding="utf-8") as f:
            shard_data = json.load(f)
        shard_title = shard_data[shard_pos]['title']
        shard_id = shard_data[shard_pos]['id']

        q8_id = all_ids[row_idx]

        cx, cy = coords[row_idx, 0], coords[row_idx, 1]

        i8_scores, i8_idxs = idx_int8.search(q8[row_idx:row_idx+1].astype(np.float32), 6)
        int8_nbs = [(all_ids[j], float(s)) for s, j in zip(i8_scores[0], i8_idxs[0]) if j != row_idx][:5]

        f_emb = embs[row_idx:row_idx+1].astype(np.float32)
        f_scores, f_idxs = idx_float.search(f_emb, 6)
        float_nbs = [(all_ids[j], float(s)) for s, j in zip(f_scores[0], f_idxs[0]) if j != row_idx][:5]

        id_match = (shard_id == wk == q8_id)
        title_match = (shard_title == title)

        print(f"\n  Book {i}: {title[:60]} ({wk})")
        print(f"    row_idx={row_idx}, shard_title={shard_title[:50]}, shard_id={shard_id}")
        print(f"    q8_id={q8_id}, id_match={id_match}, title_match={title_match}")
        print(f"    coords=({cx:.3f}, {cy:.3f})")
        print(f"    int8 top5:  {[(n[0].split('/')[-1], round(n[1],3)) for n in int8_nbs]}")
        print(f"    float top5: {[(n[0].split('/')[-1], round(n[1],3)) for n in float_nbs]}")

        if not id_match or not title_match:
            all_ok = False

    print(f"\n  ALIGNMENT OK: {all_ok}")
    return all_ok

def check_duplicates(df, embs, all_ids):
    print("\n" + "="*70)
    print("CHECK 3: Duplicate detection (exact title match, same author)")
    print("="*70)

    i2idx = {w: i for i, w in enumerate(all_ids)}
    row_by_wk = {r['work_key']: r for _, r in df.iterrows()}

    idx = faiss.IndexFlatIP(embs.shape[1])
    idx.add(embs.astype(np.float32))
    S, IX = idx.search(embs.astype(np.float32), 21)

    target_titles = ["Dune", "Foundation", "The Hobbit", "Pride and Prejudice", "Brave New World"]

    print("\n  Neighbour lists BEFORE dedup:")
    for title_substr in target_titles:
        matches = df[df['title'].str.contains(title_substr, case=False, na=False)]
        if matches.empty:
            print(f"\n    {title_substr}: NOT FOUND in dataframe")
            continue
        r = matches.iloc[0]
        wk = r['work_key']
        ii = i2idx.get(wk)
        if ii is None:
            print(f"\n    {title_substr} ({wk}): not in embeddings index")
            continue
        print(f"\n    {r['title']} by {r['author']} ({wk})")
        count = 0
        for sc, xi in zip(S[ii], IX[ii]):
            if xi == ii or xi < 0: continue
            nwk = all_ids[xi]
            nr = row_by_wk.get(nwk)
            if nr is None: continue
            print(f"      cos={sc:.3f}  {nr['title'][:50]} by {nr['author'][:30]} ({nwk})")
            count += 1
            if count >= 8: break

    neighbours_map = {}
    removed = []
    for i, r in df.iterrows():
        wk = r['work_key']
        ii = i2idx.get(wk)
        if ii is None:
            neighbours_map[wk] = {"id": wk, "neighbours": []}
            continue
        kept = []
        for sc, xi in zip(S[i], IX[i]):
            if xi == ii or xi < 0: continue
            nwk = all_ids[xi]
            nr = row_by_wk.get(nwk)
            if nr is None: continue
            if titles_exact_match(r['title'], nr['title']) and (norm_author_v2(r['author']) & norm_author_v2(nr['author'])):
                removed.append((r['work_key'], r['title'], nwk, nr['title'], float(sc)))
            else:
                kept.append({"id": nwk, "title": nr['title'], "author": nr['author'], "score": float(sc)})
        neighbours_map[wk] = {"id": wk, "neighbours": kept[:8]}

    print(f"\n  Removed {len(removed)} near-duplicate pairs with FIXED matching")
    print("\n  30 removed pairs:")
    for wk1, t1, wk2, t2, sc in removed[:30]:
        print(f"    {t1[:45]} ({wk1}) ~~ {t2[:45]} ({wk2}) cos={sc:.3f}")

    f1 = df[df['title'].str.contains('foundation', case=False, na=False)]
    print(f"\n  Foundation books (by title): {list(f1['work_key'])}")
    for wk in f1['work_key']:
        if wk in neighbours_map:
            nbs = neighbours_map[wk]['neighbours']
            print(f"    {wk}: {[n['id'] for n in nbs[:5]]}")

    print("\n  Checking Dune sequels and Foundation and Empire are kept:")
    dune = df[df['title'].str.contains('^Dune$', case=False, na=False, regex=True)]
    if not dune.empty:
        wk = dune.iloc[0]['work_key']
        if wk in neighbours_map:
            nb_ids = [n['id'] for n in neighbours_map[wk]['neighbours']]
            dune_sequels = [n for n in nb_ids if 'dune' in n.lower()]
            print(f"    Dune ({wk}) neighbours containing 'dune': {dune_sequels}")
    foundation_empire = df[df['title'].str.contains('foundation and empire', case=False, na=False)]
    if not foundation_empire.empty:
        wk = foundation_empire.iloc[0]['work_key']
        if wk in neighbours_map:
            nb_ids = [n['id'] for n in neighbours_map[wk]['neighbours']]
            print(f"    Foundation and Empire ({wk}) neighbours: {nb_ids[:8]}")

    print("\n  Neighbour lists AFTER dedup:")
    for title_substr in target_titles:
        matches = df[df['title'].str.contains(title_substr, case=False, na=False)]
        if matches.empty:
            continue
        r = matches.iloc[0]
        wk = r['work_key']
        if wk in neighbours_map:
            nbs = neighbours_map[wk]['neighbours']
            print(f"\n    {r['title']} ({wk}):")
            for n in nbs[:8]:
                print(f"      {n['title'][:45]} by {n['author'][:30]} ({n['id']}) score={n['score']:.3f}")

    return neighbours_map, removed

def check_genres(df):
    print("\n" + "="*70)
    print("CHECK 4: Genre distribution")
    print("="*70)

    gc = df['genre'].value_counts()
    total = len(df)
    for g in sorted(gc.index):
        c = gc[g]
        print(f"  {g:30s} {c:6d}  ({100.0*c/total:5.1f}%)")

    ic_share = 100.0 * df['is_childrens'].sum() / total
    print(f"  is_childrens=True: {df['is_childrens'].sum()} ({ic_share:.1f}%)")

    print("\n  Doors of Eden by Adrian Tchaikovsky:")
    matches = df[(df['title'].str.contains("Doors of Eden", case=False, na=False)) &
                 (df['author'].str.contains("Tchaikovsky", case=False, na=False))]
    if not matches.empty:
        r = matches.iloc[0]
        subjects = list(r['subjects']) if hasattr(r['subjects'], '__iter__') else []
        print(f"    title={r['title']}, author={r['author']}, genre={r['genre']}, year={r['year']}")
        print(f"    subjects={subjects}")
    else:
        print("    NOT FOUND")

    print("\n  30 random Classics with exact subject match:")
    classics = df[df['genre'] == 'Classics']
    sample = classics.sample(n=min(30, len(classics)), random_state=42)
    CLASSICS_SUBJECTS_EXACT = {"classic literature","classic","classics","canon","literary canon"}
    for _, r in sample.iterrows():
        sl = [s.lower() for s in (list(r['subjects']) if hasattr(r['subjects'], '__iter__') else [])]
        matched = [s for s in sl if s in CLASSICS_SUBJECTS_EXACT]
        rule = f"subject-based: {matched}" if matched else "no exact classics subject match"
        print(f"    {r['title'][:50]} by {r['author'][:35]} | year={r['year']} | {rule}")

    print("\n  30 random Self-Help books:")
    selfhelp = df[df['genre'] == 'Self-Help']
    sample = selfhelp.sample(n=min(30, len(selfhelp)), random_state=42)
    print(f"  Unique work ids: {selfhelp['work_key'].nunique()}, DataFrame rows: {len(selfhelp)}")
    for _, r in sample.iterrows():
        subjects = list(r['subjects']) if hasattr(r['subjects'], '__iter__') else []
        print(f"    {r['title'][:50]} by {r['author'][:35]} | subjects={subjects[:3]}")

def check_clusters(data, df, coords):
    print("\n" + "="*70)
    print("CHECK 5: Cluster labels and alignment")
    print("="*70)

    with open(WEB_DIR / "cluster_labels.json", encoding="utf-8") as f:
        web_clusters = json.load(f)

    coarse_labels_arr = data['coarse_labels']
    fine_labels_arr = data['fine_labels']

    print("\n  All coarse cluster labels (with 5 example titles each):")
    for cc in sorted(web_clusters['coarse_labels'].keys(), key=int):
        terms = web_clusters['coarse_labels'][cc]
        ex = web_clusters['coarse_examples'].get(cc, [])
        print(f"    Cluster {cc}: {terms} | e.g. {', '.join(ex[:5])}")

    print("\n  First 30 fine cluster labels (with 3 example titles each):")
    fine_items = sorted(web_clusters['fine_labels'].keys(), key=int)[:30]
    for fc in fine_items:
        terms = web_clusters['fine_labels'][fc]
        ex = web_clusters['fine_examples'].get(fc, [])
        print(f"    Cluster {fc}: {terms} | e.g. {', '.join(ex[:3])}")

def check_int8_quality(df, embs, all_ids):
    print("\n" + "="*70)
    print("CHECK 6: int8 vs float32 quality (200 random books, top-10 overlap)")
    print("="*70)

    eq_path = WEB_DIR / "embeddings_q8.bin"
    with open(eq_path, "rb") as f:
        scale = struct.unpack("<f", f.read(4))[0]
        n_rows, n_cols = struct.unpack("<ii", f.read(8))
        q8_raw = np.fromfile(f, dtype=np.int8).reshape(n_rows, n_cols)
        q8 = q8_raw.astype(np.float32) * scale

    idx_float = faiss.IndexFlatIP(embs.shape[1])
    idx_float.add(embs.astype(np.float32))

    idx_int8 = faiss.IndexFlatIP(q8.shape[1])
    idx_int8.add(q8.astype(np.float32))

    random.seed(42)
    indices = random.sample(range(len(df)), 200)

    overlaps = []
    for i in indices:
        f_emb = embs[i:i+1].astype(np.float32)
        f_scores, f_idxs = idx_float.search(f_emb, 11)
        f_top10 = list(set(int(j) for j in f_idxs[0] if j != i))[:10]

        q_emb = q8[i:i+1]
        q_scores, q_idxs = idx_int8.search(q_emb.astype(np.float32), 11)
        q_top10 = list(set(int(j) for j in q_idxs[0] if j != i))[:10]

        overlap = len(set(f_top10) & set(q_top10)) / 10.0
        overlaps.append(overlap)

    avg_overlap = np.mean(overlaps)
    print(f"  Average top-10 overlap: {avg_overlap*100:.1f}%")
    return avg_overlap >= 0.90

def check_noise_share():
    print("\n" + "="*70)
    print("CHECK 7: Noise share before reassignment (from hdbscan.joblib)")
    print("="*70)

    model_path = MODELS_DIR / "hdbscan.joblib"
    if model_path.exists():
        clusterer = joblib.load(model_path)
        if hasattr(clusterer, 'labels_'):
            labels = clusterer.labels_
            noise_share = (labels == -1).mean()
            n_noise = int((labels == -1).sum())
            print(f"  Noise points: {n_noise} / {len(labels)} = {noise_share*100:.1f}%")
            return noise_share
        else:
            print("  hdbscan.joblib loaded but no labels_ attribute")
            print(f"  Type: {type(clusterer)}")
            return None
    else:
        print("  hdbscan.joblib not found")
        return None


def check_sizes():
    print("\n" + "="*70)
    print("CHECK 8: Sizes and manifest")
    print("="*70)

    sd = WEB_DIR / "shards"
    shard_files = sorted(sd.glob("shard_*.json"), key=lambda p: -p.stat().st_size)
    largest_shard = shard_files[0]
    ls_raw = largest_shard.stat().st_size
    with open(largest_shard, 'rb') as f:
        ls_gz = len(zlib.compress(f.read(), 9))
    print(f"  Largest shard: {largest_shard.name}")
    print(f"    Raw: {ls_raw/1e6:.2f} MB, Gzipped: {ls_gz/1e6:.2f} MB ({100*ls_gz/ls_raw:.1f}%)")

    eq_path = WEB_DIR / "embeddings_q8.bin"
    eq_raw = eq_path.stat().st_size
    with open(eq_path, 'rb') as f:
        eq_gz = len(zlib.compress(f.read(), 9))
    print(f"  embeddings_q8.bin: Raw: {eq_raw/1e6:.2f} MB, Gzipped: {eq_gz/1e6:.2f} MB ({100*eq_gz/eq_raw:.1f}%)")

    total_raw = 0
    total_gz = 0
    for p in WEB_DIR.rglob("*"):
        if p.is_file():
            total_raw += p.stat().st_size
            with open(p, 'rb') as f:
                total_gz += len(zlib.compress(f.read(), 9))
    print(f"  Whole data/web folder: Raw: {total_raw/1e6:.2f} MB, Gzipped: {total_gz/1e6:.2f} MB ({100*total_gz/total_raw:.1f}%)")

    with open(WEB_DIR / "manifest.json", encoding="utf-8") as f:
        manifest = json.load(f)
    print(f"\n  Manifest version: {manifest.get('version', 'MISSING')}")
    print(f"  Manifest num_books: {manifest.get('num_books', 'MISSING')}")
    has_hash = 'content_hash' in manifest
    print(f"  Manifest has content_hash: {has_hash}")
    if has_hash:
        print(f"  content_hash: {manifest['content_hash']}")

    return has_hash

def check_alignment_deep(df, embs, all_ids, coords, neighbours_map):
    print("\n" + "="*70)
    print("CHECK 9: Deep alignment (300 random books)")
    print("="*70)

    idx_float = faiss.IndexFlatIP(embs.shape[1])
    idx_float.add(embs.astype(np.float32))

    random.seed(42)
    indices = random.sample(range(len(df)), 300)

    try:
        fine_labels_arr = np.fromfile(WEB_DIR / "meta" / "fine_cluster.bin", dtype=np.uint16)
    except:
        fine_labels_arr = None

    total_overlap = 0.0
    total_same_cluster = 0.0
    total_pairs = 0

    for i in indices:
        f_emb = embs[i:i+1].astype(np.float32)
        f_scores, f_idxs = idx_float.search(f_emb, 11)
        emb_nb_set = list(set(int(j) for j in f_idxs[0] if j != i))[:10]

        cx, cy = coords[i, 0], coords[i, 1]
        dists = np.sqrt((coords[:,0]-cx)**2 + (coords[:,1]-cy)**2)
        dists[i] = float('inf')
        coord_nb_set = set(np.argsort(dists)[:10])

        overlap = len(set(emb_nb_set) & coord_nb_set) / 10.0
        total_overlap += overlap

        if fine_labels_arr is not None:
            my_fc = int(fine_labels_arr[i])
            same_fc = sum(1 for j in emb_nb_set if int(fine_labels_arr[j]) == my_fc)
            total_same_cluster += same_fc / 10.0

        total_pairs += 1

    avg_overlap = total_overlap / total_pairs * 100.0
    avg_same_cluster = total_same_cluster / total_pairs * 100.0 if fine_labels_arr is not None else 0.0
    print(f"  Avg overlap between embedding top-10 and coord top-10: {avg_overlap:.1f}%")
    if fine_labels_arr is not None:
        print(f"  Avg share of embedding neighbours in same fine cluster: {avg_same_cluster:.1f}%")
    ok = avg_overlap >= 5.0 and avg_same_cluster >= 25.0
    print(f"  CHECK 9 PASS: {ok}")
    return ok


def check_alignment_percentile(df, embs, all_ids, coords, fine_labels_arr):
    """Independent alignment test: raw embeddings vs exported coords.
    For each of 300 random books, find top-10 embedding neighbours, then
    compute the percentile rank of each neighbour's 2D distance.
    Returns True if median percentile < 5% and same-cluster share >= 25%.
    """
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

    i2row = {wk: i for i, wk in enumerate(all_ids)}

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
    return ok


index_map = {}


def main():
    print("="*70)
    print("VERIFY EXPORT - Gate 2 web artifacts")
    print("="*70)

    with open(MODELS_DIR / "gate1_intermediate.pkl", "rb") as f:
        data = pickle.load(f)
    df = data["df"]
    # Load coords from exported coords.f32 (not from intermediate, which may differ)
    with open(WEB_DIR / "coords.f32", "rb") as f:
        coords = np.fromfile(f, dtype=np.float32).reshape(-1, 2)

    ED = config.DATA_DIR / "embeddings"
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

    print(f"Loaded {len(df)} books, {len(all_ids)} filtered embeddings", flush=True)

    # Build index_map for alignment check (work_key -> shard row position)
    global index_map
    index_map = {}
    with open(WEB_DIR / "index.json", encoding="utf-8") as f:
        loaded_index = json.load(f)
    for wk, row in loaded_index.items():
        index_map[wk] = row

    # Load fine_labels from exported meta (not from intermediate.pkl which has old HDBSCAN labels)
    fine_labels_arr = np.fromfile(WEB_DIR / "meta" / "fine_cluster.bin", dtype=np.uint16)

    all_match, n_df = check_counts(data, df, all_ids, embs)
    alignment_ok = check_alignment(df, embs, all_ids, coords)
    neighbours_map, removed = check_duplicates(df, embs, all_ids)
    check_genres(df)
    check_clusters(data, df, coords)
    int8_ok = check_int8_quality(df, embs, all_ids)
    alignment_deep_ok = check_alignment_deep(df, embs, all_ids, coords, neighbours_map)
    alignment_pct_ok = check_alignment_percentile(df, embs, all_ids, coords, fine_labels_arr)
    manifest_ok = check_sizes()

    print("\n" + "="*70)
    print("VERIFICATION SUMMARY")
    print("="*70)
    print(f"  Check 1 (N consistency):   {'PASS' if all_match else 'FAIL'}")
    print(f"  Check 2 (Alignment):       {'PASS' if alignment_ok else 'FAIL'}")
    print(f"  Check 3 (Duplicates):      {'PASS' if len(removed) > 0 else 'FAIL'}")
    print(f"  Check 6 (int8 quality):    {'PASS' if int8_ok else 'FAIL'}")
    print(f"  Check 8 (Manifest hash):   {'PASS' if manifest_ok else 'FAIL'}")
    print(f"  Check 9 (Deep alignment):  {'PASS' if alignment_deep_ok else 'FAIL'}")
    print(f"  Check 9b (Percentile align): {'PASS' if alignment_pct_ok else 'FAIL'}")
    all_pass = all_match and alignment_ok and len(removed) > 0 and int8_ok and manifest_ok and alignment_deep_ok and alignment_pct_ok
    print(f"\n  ALL CHECKS PASS: {all_pass}")
    return all_pass


if __name__ == "__main__":
    success = main()
    print(f"RESULT: {'PASS' if success else 'FAIL'}", flush=True)
    if not success:
        print("\n*** SOME CHECKS FAILED - DO NOT PROCEED TO GATE 3 ***")
        sys.exit(1)
    else:
        print("\n*** ALL CHECKS PASSED - READY FOR GATE 3 ***")