"""
Phase 2b Gate 1 (fix round): Project, cluster, and index the 50k embedded books.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Dict, List, Set, Tuple

import faiss
try:
    import hnswlib
    HNSW_AVAILABLE = True
except ImportError:
    HNSW_AVAILABLE = False
import joblib
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from dotenv import load_dotenv
from hdbscan import HDBSCAN
from lingua import LanguageDetectorBuilder, Language
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import KMeans
from sklearn.preprocessing import LabelEncoder
from tqdm import tqdm
import umap

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

load_dotenv()

EMBEDDINGS_DIR = config.EMBEDDINGS_DIR
PARQUET_DIR = config.PARQUET_DIR
MODELS_DIR = config.DATA_DIR / "models"
EMBEDDING_MODEL = config.EMBEDDING_MODEL
EMBEDDING_DIM = 384

MODELS_DIR.mkdir(parents=True, exist_ok=True)

GENERIC_SUBJECTS = {
    "fiction", "fiction, general", "general", "large type books",
    "new york times bestseller", "accessible book", "protected daisy",
    "juvenile fiction", "juvenile literature", "children's fiction",
    "children's literature", "english fiction", "american fiction",
    "british fiction", "literature", "fiction in english",
}

GENRE_BUCKETS = [
    (["classic literature", "classics", "classic"], "Classics"),
    (["children", "juvenile", "picture book", "children's", "juvenile fiction", "children's fiction"], "Children's"),
    (["biography", "autobiography", "memoir", "memoirs"], "Non-fiction/Biography"),
    (["poetry", "poem", "poetic", "drama", "play", "plays", "theater", "theatre"], "Poetry & Drama"),
    (["religion", "christianity", "christian", "bible", "theology", "spiritual", "spirituality", "islam", "judaism", "buddhism", "hinduism"], "Religion & Philosophy"),
    (["business", "management", "economics", "finance", "accounting", "marketing", "entrepreneur"], "Business"),
    (["fantasy"], "Fantasy"),
    (["science fiction", "sci-fi"], "Sci-Fi"),
    (["mystery", "thriller", "detective", "crime"], "Mystery & Thriller"),
    (["romance", "love story"], "Romance"),
    (["historical fiction", "history"], "Historical Fiction"),
    (["literary fiction", "literature"], "General Fiction"),
    (["horror", "gothic"], "Horror"),
    (["science", "philosophy", "psychology", "physics", "biology", "mathematics"], "Science & Ideas"),
    (["self-help", "self help", "personal growth", "self-improvement", "motivational", "habit"], "Self-Help"),
    (["fiction", "fiction, general", "novel", "novels"], "General Fiction"),
]

FALLBACK_GENRE = "Other"

CHILDRENS_SUBJECTS = {"children", "juvenile", "picture book", "children's", "juvenile fiction", "children's fiction", "children's literature", "juvenile literature"}

GENRE_COLORS = {
    "Fantasy": "#e8590c",
    "Sci-Fi": "#1c7ed6",
    "Mystery & Thriller": "#2f9e44",
    "Romance": "#d6336c",
    "Historical Fiction": "#9c36b5",
    "General Fiction": "#f08c00",
    "Horror": "#0c8599",
    "Classics": "#c92a2a",
    "Science & Ideas": "#5c940d",
    "Self-Help": "#7048e8",
    "Non-fiction/Biography": "#c92a2a",
    "Children's": "#0c8599",
    "Religion & Philosophy": "#7048e8",
    "Poetry & Drama": "#d6336c",
    "Business": "#5c940d",
    "Other": "#888888",
}

CLASSICS_SUBJECTS = {
    "classic literature", "classic", "classics", "english literature",
    "american literature", "world literature", "canon", "literary canon",
}

CLASSIC_AUTHORS = {
    "austen", "dickens", "tolstoy", "dostoevsky", "hemingway", "fitzgerald",
    "shakespeare", "melville", "homer", "virgil", "dante", "chaucer",
    "twain", "bront", "bronte", "eliot", "woolf", "joyce",
    "kafka", "camus", "orwell", "huxley", "wells",
    "shelley", "stoker", "wilde", "poe", "hawthorne", "wharton",
    "cather", "frost", "dickinson", "whitman", "thoreau",
}

SELF_HELP_KEYWORDS = ["self-help", "self help", "personal growth", "self-improvement", "motivational", "habit", "success", "psychology"]


def assign_genre_bucket(subjects: List[str], title: str = "", author: str = "", year=None) -> Tuple[str, bool]:
    subjects_lower = [s.lower() for s in subjects]
    subjects_str = " | ".join(subjects_lower)
    title_lower = title.lower()
    author_lower = author.lower()

    is_childrens = any(kw in subjects_str for kw in CHILDRENS_SUBJECTS)

    is_classics = False
    if any(kw in subjects_str for kw in CLASSICS_SUBJECTS):
        is_classics = True
    elif year is not None:
        try:
            y = int(year)
            if y < 1930 and any(a in author_lower for a in CLASSIC_AUTHORS):
                is_classics = True
        except (ValueError, TypeError):
            pass

    if is_classics:
        return "Classics", is_childrens

    for keywords, genre in GENRE_BUCKETS:
        for kw in keywords:
            kw_l = kw.lower()
            for s in subjects_lower:
                if kw_l in s:
                    return genre, is_childrens

    return FALLBACK_GENRE, is_childrens


def normalize_title_author(title: str, author: str) -> str:
    combined = (title + "||" + author).lower()
    combined = re.sub(r"[^a-z0-9]+", "", combined)
    return combined


def are_near_duplicates(t1: str, a1: str, t2: str, a2: str, cos_score: float) -> bool:
    norm_author_same = normalize_title_author("", a1) == normalize_title_author("", a2)
    if not norm_author_same:
        return False
    n1 = normalize_title_author(t1, "")
    n2 = normalize_title_author(t2, "")
    title_similar = n1 == n2 or n1 in n2 or n2 in n1
    return title_similar or cos_score >= 0.90


def load_embeddings() -> Tuple[np.ndarray, List[str]]:
    all_ids_path = EMBEDDINGS_DIR / "all_ids.json"
    with open(all_ids_path, "r", encoding="utf-8") as f:
        all_ids = json.load(f)

    chunk_files = sorted(EMBEDDINGS_DIR.glob("embeddings_*_chunk_*.npy"))
    all_embs = []
    for cf in tqdm(chunk_files, desc="Loading embedding chunks"):
        arr = np.load(cf).astype(np.float32)
        all_embs.append(arr)

    embeddings = np.vstack(all_embs)
    print(f"Loaded {embeddings.shape[0]} embeddings, dim={embeddings.shape[1]}")
    return embeddings, all_ids


def load_parquet_records() -> pd.DataFrame:
    files = sorted(PARQUET_DIR.glob("books_*.parquet"))
    dfs = []
    for f in tqdm(files, desc="Loading Parquet"):
        t = pq.read_table(f)
        dfs.append(t.to_pandas())
    df = pd.concat(dfs, ignore_index=True)
    print(f"Loaded {len(df)} Parquet records")
    return df


def join_and_sort(embeddings: np.ndarray, all_ids: List[str], df: pd.DataFrame) -> Tuple[np.ndarray, pd.DataFrame]:
    emb_id_to_row = {wid: i for i, wid in enumerate(all_ids)}

    df_emb = df[df["work_key"].isin(set(all_ids))].copy()
    print(f"Parquet records with embeddings: {len(df_emb)}")

    df_emb["emb_row"] = df_emb["work_key"].map(emb_id_to_row)
    df_emb = df_emb.dropna(subset=["emb_row"])
    df_emb["emb_row"] = df_emb["emb_row"].astype(int)

    df_emb = df_emb.sort_values("popularity", ascending=False, kind="mergesort").reset_index(drop=True)

    sorted_emb_rows = df_emb["emb_row"].values
    sorted_embeddings = embeddings[sorted_emb_rows]

    print(f"Sorted by popularity: {len(df_emb)} books")
    return sorted_embeddings, df_emb


def verify_alignment(df: pd.DataFrame, embeddings: np.ndarray, n: int = 5) -> None:
    import random
    random.seed(42)
    sample_idx = random.sample(range(len(df)), n)
    print(f"\n--- Verification: {n} random books ---")
    for i in sample_idx:
        row = df.iloc[i]
        wk = row["work_key"]
        emb_row = row["emb_row"]
        print(f"  {wk} | {row['title'][:50]} | emb_row={emb_row} | pop={row['popularity']}")


# ---------------------------------------------------------------------------
# Step 1: Nearest-neighbour sanity check
# ---------------------------------------------------------------------------
def neighbour_sanity_check(df: pd.DataFrame, embeddings: np.ndarray) -> None:
    import faiss

    id_to_row = {wid: i for i, wid in enumerate(df["work_key"].tolist())}

    index = faiss.IndexFlatIP(embeddings.shape[1])
    index.add(embeddings.astype(np.float32))

    well_known = ["1984", "Pride and Prejudice", "Dune", "Harry Potter", "The Hobbit"]
    print("\n--- Nearest-Neighbour Sanity Check ---")
    for title_substr in well_known:
        matches = df[df["title"].str.contains(title_substr, case=False, na=False)]
        if matches.empty:
            print(f"  {title_substr}: NOT FOUND")
            continue
        row = matches.iloc[0]
        q_idx = id_to_row[row["work_key"]]
        q_emb = embeddings[q_idx:q_idx + 1].astype(np.float32)
        scores, idxs = index.search(q_emb, 6)
        print(f"\n  Query: {row['title']} by {row['author']} [{row['genre']}]")
        for s, idx in zip(scores[0], idxs[0]):
            if idx == q_idx:
                continue
            nb = df.iloc[idx]
            print(f"    {float(s):.3f}  {nb['title']} by {nb['author']} [{nb['genre']}]")


# ---------------------------------------------------------------------------
# Step 2: Language detection with confidence
# ---------------------------------------------------------------------------
def language_detection(df: pd.DataFrame) -> Tuple[pd.DataFrame, int, List[Tuple]]:
    """Build lingua with all languages, report flagged count with confidence, return indices to drop."""
    detector = LanguageDetectorBuilder.from_all_languages().build()

    tests = [
        "Hola mundo, esto es una prueba en español",
        "Bonjour le monde, ceci est un test en français",
        "Hallo Welt, dies ist ein Test auf Deutsch",
        "Ciao mondo, questo è un test in italiano",
        "Olá mundo, isto é um teste em português",
    ]
    print("\n--- Language Detector Test ---")
    for t in tests:
        lang = detector.detect_language_of(t)
        print(f"  '{t[:40]}...' -> {lang}")

    # Check confidence on all descriptions
    flagged_indices = []
    flagged_examples = []
    borderline_examples = []

    for i, row in df.iterrows():
        desc = str(row["description"]) if pd.notna(row["description"]) else ""
        if len(desc.strip()) < 5:
            continue
        try:
            lang = detector.detect_language_of(desc)
            conf = detector.compute_language_confidence(desc, lang)
            if lang != Language.ENGLISH:
                flagged_indices.append(i)
                if len(flagged_examples) < 10:
                    flagged_examples.append((row["work_key"], row["title"], lang.name, conf, desc[:60]))
                if 0.5 < conf < 0.7 and len(borderline_examples) < 10:
                    borderline_examples.append((row["work_key"], row["title"], lang.name, conf, desc[:60]))
        except Exception:
            pass

    print(f"\n  Non-English descriptions flagged: {len(flagged_indices)} / {len(df)}")
    print("  High-confidence examples:")
    for wk, title, lang, conf, desc in flagged_examples:
        print(f"    {wk} | {title[:50]} | {lang} (conf={conf:.3f}) | {desc}...")
    print("  Borderline examples (0.5 < conf < 0.7):")
    for wk, title, lang, conf, desc in borderline_examples:
        print(f"    {wk} | {title[:50]} | {lang} (conf={conf:.3f}) | {desc}...")

    # Drop flagged books
    df_clean = df.drop(index=flagged_indices).reset_index(drop=True)
    print(f"\n  After dropping non-English: {len(df_clean)} books (dropped {len(flagged_indices)})")
    return df_clean, len(flagged_indices), flagged_examples


# ---------------------------------------------------------------------------
# Step 3: Genre bucket assignment
# ---------------------------------------------------------------------------
def assign_genres(df: pd.DataFrame) -> pd.DataFrame:
    print("\n--- Genre Bucket Assignment ---")
    results = df.apply(
        lambda r: assign_genre_bucket(
            list(r["subjects"]) if hasattr(r["subjects"], "__iter__") and not isinstance(r["subjects"], str) else [],
            r["title"], r["author"], r["year"]
        ),
        axis=1
    )
    df["genre"] = [r[0] for r in results]
    df["is_childrens"] = [r[1] for r in results]

    genre_counts = df["genre"].value_counts()
    print("New genre distribution:")
    for g, c in genre_counts.items():
        print(f"  {g}: {c} ({100.0*c/len(df):.1f}%)")
    other_share = 100.0 * genre_counts.get("Other", 0) / len(df)
    print(f"  'Other' share: {other_share:.1f}%")
    print(f"  is_childrens=True: {df['is_childrens'].sum()} ({100.0*df['is_childrens'].sum()/len(df):.1f}%)")
    return df


# ---------------------------------------------------------------------------
# Step 4: UMAP 2D
# ---------------------------------------------------------------------------
def umap_2d(embeddings: np.ndarray) -> Tuple[np.ndarray, umap.UMAP]:
    print("\n--- UMAP 2D ---")
    t0 = time.time()
    reducer = umap.UMAP(
        n_components=2,
        metric="cosine",
        n_neighbors=15,
        min_dist=0.1,
        random_state=42,
    )
    coords = reducer.fit_transform(embeddings).astype(np.float32)
    dt = time.time() - t0
    print(f"  Runtime: {dt:.1f}s")
    print(f"  Coords shape: {coords.shape}, x=[{coords[:,0].min():.3f},{coords[:,0].max():.3f}], y=[{coords[:,1].min():.3f},{coords[:,1].max():.3f}]")
    return coords, reducer


# ---------------------------------------------------------------------------
# Step 5: Clustering
# ---------------------------------------------------------------------------
def cluster_books(embeddings: np.ndarray, coords_2d: np.ndarray) -> Tuple[np.ndarray, np.ndarray, HDBSCAN, KMeans, umap.UMAP, np.ndarray, int, int]:
    """UMAP 10D -> HDBSCAN fine clusters -> coarse clusters via KMeans on centroids."""
    print("\n--- Clustering ---")

    t0 = time.time()
    reducer_10d = umap.UMAP(
        n_components=10,
        metric="cosine",
        n_neighbors=15,
        min_dist=0.1,
        random_state=42,
    )
    emb_10d = reducer_10d.fit_transform(embeddings)
    dt = time.time() - t0
    print(f"  UMAP 10D runtime: {dt:.1f}s")

    t0 = time.time()
    clusterer = HDBSCAN(
        min_cluster_size=40,
        min_samples=10,
        metric="euclidean",
        cluster_selection_method="eom",
    )
    fine_labels = clusterer.fit_predict(emb_10d)
    dt = time.time() - t0
    n_fine = len(set(fine_labels)) - (1 if -1 in fine_labels else 0)
    n_noise = int((fine_labels == -1).sum())
    print(f"  HDBSCAN runtime: {dt:.1f}s")
    print(f"  Fine clusters: {n_fine}, noise points: {n_noise} ({100.0*n_noise/len(fine_labels):.1f}%) BEFORE reassignment")

    fine_labels_assigned = fine_labels.copy()
    if n_noise > 0:
        unique_clusters = [c for c in set(fine_labels) if c != -1]
        centroids = {}
        for c in unique_clusters:
            mask = fine_labels == c
            centroids[c] = emb_10d[mask].mean(axis=0)
        noise_mask = fine_labels == -1
        noise_indices = np.where(noise_mask)[0]
        for idx in noise_indices:
            best_c = -1
            best_dist = float("inf")
            for c, cent in centroids.items():
                dist = float(np.linalg.norm(emb_10d[idx] - cent))
                if dist < best_dist:
                    best_dist = dist
                    best_c = c
            fine_labels_assigned[idx] = best_c

    unique_fine = sorted(set(fine_labels_assigned))
    fine_centroids = []
    for c in unique_fine:
        mask = fine_labels_assigned == c
        fine_centroids.append(emb_10d[mask].mean(axis=0))
    fine_centroids = np.array(fine_centroids)

    n_coarse = min(25, max(5, len(unique_fine) // 5))
    if n_coarse > len(unique_fine):
        n_coarse = len(unique_fine)
    t0 = time.time()
    kmeans = KMeans(n_clusters=n_coarse, random_state=42, n_init=10)
    coarse_labels = kmeans.fit_predict(fine_centroids)
    dt = time.time() - t0
    print(f"  Coarse clusters (KMeans): {n_coarse}, runtime: {dt:.1f}s")

    fine_to_coarse = {c: int(coarse_labels[i]) for i, c in enumerate(unique_fine)}
    coarse_per_book = np.array([fine_to_coarse[c] for c in fine_labels_assigned])

    # Cluster size distribution
    sizes = []
    for c in unique_fine:
        mask = fine_labels_assigned == c
        sizes.append(int(mask.sum()))
    sizes.sort()
    print(f"  Fine cluster sizes: smallest={sizes[0]}, median={sizes[len(sizes)//2]}, largest={sizes[-1]}")

    return fine_labels_assigned, coarse_per_book, clusterer, kmeans, reducer_10d, fine_centroids, n_noise, n_fine


# ---------------------------------------------------------------------------
# Step 6: Cluster labels via TF-IDF with over-representation scoring
# ---------------------------------------------------------------------------
def label_clusters(df: pd.DataFrame, fine_labels: np.ndarray, coarse_labels: np.ndarray,
                   coords_2d: np.ndarray) -> Dict:
    print("\n--- Cluster Labels (TF-IDF + over-representation) ---")

    global_subject_counts: Dict[str, int] = {}
    for i, row in df.iterrows():
        subjects = row["subjects"]
        if subjects is None:
            continue
        try:
            if hasattr(subjects, "__iter__") and not isinstance(subjects, str):
                subj_list = list(subjects)
            else:
                subj_list = [subjects] if subjects else []
        except (ValueError, TypeError):
            subj_list = []
        for s in subj_list:
            s_lower = s.lower().strip()
            if s_lower:
                global_subject_counts[s_lower] = global_subject_counts.get(s_lower, 0) + 1

    sorted_global = sorted(global_subject_counts.items(), key=lambda x: -x[1])
    print("\n  Top 40 most frequent subjects overall:")
    for s, c in sorted_global[:40]:
        print(f"    {c:5d}  {s}")

    print(f"\n  Proposed exclusion list (generic subjects):")
    for s in sorted(GENERIC_SUBJECTS):
        print(f"    {s}")

    fine_to_subjects: Dict[int, List[str]] = {}
    for i, row in df.iterrows():
        fc = int(fine_labels[i])
        subjects = row["subjects"]
        if subjects is None:
            continue
        try:
            if hasattr(subjects, "__iter__") and not isinstance(subjects, str):
                subj_list = [s.lower().strip() for s in list(subjects)]
            else:
                subj_list = [subjects.lower().strip()] if subjects else []
        except (ValueError, TypeError):
            subj_list = []
        fine_to_subjects.setdefault(fc, []).extend(subj_list)

    fine_labels_out = {}
    for c in sorted(fine_to_subjects.keys()):
        subj_list = fine_to_subjects[c]
        cluster_counts: Dict[str, int] = {}
        for s in subj_list:
            cluster_counts[s] = cluster_counts.get(s, 0) + 1

        scored = []
        for s, cfreq in cluster_counts.items():
            if s in GENERIC_SUBJECTS:
                continue
            gfreq = global_subject_counts.get(s, 1)
            overrep = cfreq / gfreq
            scored.append((overrep, s, cfreq))

        scored.sort(reverse=True)
        top_terms = [s for _, s, _ in scored[:3]]
        fine_labels_out[c] = top_terms if top_terms else ["untitled"]

    coarse_to_subjects: Dict[int, List[str]] = {}
    for i, row in df.iterrows():
        cc = int(coarse_labels[i])
        subjects = row["subjects"]
        if subjects is None:
            continue
        try:
            if hasattr(subjects, "__iter__") and not isinstance(subjects, str):
                subj_list = [s.lower().strip() for s in list(subjects)]
            else:
                subj_list = [subjects.lower().strip()] if subjects else []
        except (ValueError, TypeError):
            subj_list = []
        coarse_to_subjects.setdefault(cc, []).extend(subj_list)

    coarse_labels_out = {}
    for cc in sorted(coarse_to_subjects.keys()):
        subj_list = coarse_to_subjects[cc]
        cluster_counts: Dict[str, int] = {}
        for s in subj_list:
            cluster_counts[s] = cluster_counts.get(s, 0) + 1

        scored = []
        for s, cfreq in cluster_counts.items():
            if s in GENERIC_SUBJECTS:
                continue
            gfreq = global_subject_counts.get(s, 1)
            overrep = cfreq / gfreq
            scored.append((overrep, s, cfreq))

        scored.sort(reverse=True)
        top_terms = [s for _, s, _ in scored[:2]]
        coarse_labels_out[cc] = top_terms if top_terms else ["untitled"]

    fine_centroids_2d = {}
    for c in sorted(set(fine_labels)):
        mask = fine_labels == c
        fine_centroids_2d[int(c)] = [float(coords_2d[mask, 0].mean()), float(coords_2d[mask, 1].mean())]

    coarse_centroids_2d = {}
    for c in sorted(set(coarse_labels)):
        mask = coarse_labels == c
        coarse_centroids_2d[int(c)] = [float(coords_2d[mask, 0].mean()), float(coords_2d[mask, 1].mean())]

    fine_examples: Dict[int, List[str]] = {}
    for i, row in df.iterrows():
        fc = int(fine_labels[i])
        fine_examples.setdefault(fc, []).append(row["title"])
    fine_examples = {c: v[:3] for c, v in fine_examples.items()}

    coarse_examples: Dict[int, List[str]] = {}
    for i, row in df.iterrows():
        cc = int(coarse_labels[i])
        coarse_examples.setdefault(cc, []).append(row["title"])
    coarse_examples = {c: v[:5] for c, v in coarse_examples.items()}

    print(f"\n  Fine clusters labelled: {len(fine_labels_out)}")
    print(f"  Coarse clusters labelled: {len(coarse_labels_out)}")

    print("\n  Top 30 fine cluster labels:")
    for c in sorted(fine_labels_out.keys())[:30]:
        terms = fine_labels_out[c]
        ex = fine_examples.get(c, [])
        print(f"    Cluster {c}: {', '.join(terms)} | e.g. {', '.join(ex)}")

    print("\n  All coarse cluster labels (5 examples each):")
    for c in sorted(coarse_labels_out.keys()):
        terms = coarse_labels_out[c]
        ex = coarse_examples.get(c, [])
        print(f"    Cluster {c}: {', '.join(terms)} | e.g. {', '.join(ex)}")

    return {
        "fine_labels": fine_labels_out,
        "coarse_labels": coarse_labels_out,
        "fine_centroids_2d": fine_centroids_2d,
        "coarse_centroids_2d": coarse_centroids_2d,
        "fine_examples": fine_examples,
        "coarse_examples": coarse_examples,
    }


# ---------------------------------------------------------------------------
# Step 8: Save UMAP models
# ---------------------------------------------------------------------------
def compute_neighbours(df: pd.DataFrame, embeddings: np.ndarray, n_final: int = 8, n_candidates: int = 20) -> Tuple[List[Dict], List[Tuple]]:
    """Top-n_candidates candidates per book, remove near-duplicates, keep n_final remaining.
    Also compares flat vs hnswlib on 1000 books."""
    print("\n--- FAISS Neighbours with Near-Duplicate Removal ---")
    t0 = time.time()
    index = faiss.IndexFlatIP(embeddings.shape[1])
    index.add(embeddings.astype(np.float32))

    all_scores, all_idxs = index.search(embeddings.astype(np.float32), n_candidates + 1)

    neighbours = []
    removed_pairs = []
    for i in tqdm(range(len(df)), desc="Computing neighbours"):
        row = df.iloc[i]
        candidates = []
        for s, idx in zip(all_scores[i], all_idxs[i]):
            if idx == i or idx < 0:
                continue
            nb = df.iloc[idx]
            candidates.append((idx, float(s), nb["work_key"], nb["title"], nb["author"]))

        # Remove near-duplicates: same normalised author AND (cos >= 0.90 or very similar title)
        kept = []
        for idx, s, wk, title, author in candidates:
            is_dup = False
            for kept_idx, kept_s, kept_wk, kept_title, kept_author in kept:
                if are_near_duplicates(row["title"], row["author"], title, author, s):
                    is_dup = True
                    removed_pairs.append((row["work_key"], row["title"], wk, title, s))
                    break
            if not is_dup:
                kept.append((idx, s, wk, title, author))

        kept.sort(key=lambda x: -x[1])
        nb_list = [{"id": wk, "score": s} for _, s, wk, _, _ in kept[:n_final]]
        neighbours.append({"id": row["work_key"], "neighbours": nb_list})

    dt_flat = time.time() - t0
    print(f"  Flat search runtime: {dt_flat:.1f}s")

    # HNSWlib comparison on 1000 books
    if HNSW_AVAILABLE:
        print("\n  HNSWlib comparison (1000 books):")
        sample_idx = list(range(min(1000, len(df))))
        sample_embs = embeddings[sample_idx].astype(np.float32)

        # Build HNSW index
        t0 = time.time()
        hnsw_index = hnswlib.Index(space="cosine", dim=embeddings.shape[1])
        hnsw_index.init_index(max_elements=len(df), ef_construction=200, M=16)
        hnsw_index.add_items(embeddings.astype(np.float32), list(range(len(df))))
        hnsw_index.set_ef(50)
        dt_hnsw_build = time.time() - t0

        # Query
        t0 = time.time()
        labels, distances = hnsw_index.knn_query(sample_embs, k=n_final + 1)
        dt_hnsw_query = time.time() - t0

        # Compare results
        overlap_count = 0
        for q_pos, sample_i in enumerate(sample_idx):
            flat_nbs = set()
            for s, idx in zip(all_scores[sample_i], all_idxs[sample_i]):
                if idx == sample_i or idx < 0:
                    continue
                flat_nbs.add(int(idx))
            flat_nbs = sorted(flat_nbs, key=lambda x: -float(all_scores[sample_i][list(all_idxs[sample_i]).index(x)]))[:n_final]

            hnsw_nbs = set()
            for j, idx in enumerate(labels[q_pos]):
                if idx == sample_i:
                    continue
                hnsw_nbs.add(int(idx))

            overlap = len(flat_nbs & hnsw_nbs)
            overlap_count += overlap

        avg_overlap = overlap_count / len(sample_idx)
        print(f"  HNSW build runtime: {dt_hnsw_build:.1f}s")
        print(f"  HNSW query runtime (1000 books): {dt_hnsw_query:.3f}s")
        print(f"  Average top-{n_final} overlap (flat vs HNSW): {avg_overlap:.2f} ({100.0*avg_overlap/n_final:.1f}%)")
    else:
        print("\n  HNSWlib not available (no build tools on this machine) - skipping HNSW comparison")
        dt_hnsw_build = None
        dt_hnsw_query = None
        avg_overlap = None

    dt_total = time.time() - t0
    print(f"  Total neighbour runtime: {dt_total:.1f}s")
    print(f"  Removed {len(removed_pairs)} near-duplicate pairs")

    print("\n  20 removed near-duplicate pairs:")
    for wk1, t1, wk2, t2, s in removed_pairs[:20]:
        print(f"    {t1[:40]} ({wk1}) ~~ {t2[:40]} ({wk2})  cos={s:.3f}")

    return neighbours, removed_pairs
def save_models(reducer_2d, reducer_10d, clusterer, kmeans) -> None:
    t0 = time.time()
    joblib.dump(reducer_2d, MODELS_DIR / "umap_2d.joblib")
    joblib.dump(reducer_10d, MODELS_DIR / "umap_10d.joblib")
    joblib.dump(clusterer, MODELS_DIR / "hdbscan.joblib")
    joblib.dump(kmeans, MODELS_DIR / "kmeans_coarse.joblib")
    dt = time.time() - t0
    print(f"\n  Models saved to {MODELS_DIR} in {dt:.1f}s")


# ---------------------------------------------------------------------------
# Step 9: Preview PNGs
# ---------------------------------------------------------------------------
def save_previews(df: pd.DataFrame, coords: np.ndarray, coarse_labels: np.ndarray) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    genre_encoder = LabelEncoder()
    df["genre_id"] = genre_encoder.fit_transform(df["genre"])
    genre_names = list(genre_encoder.classes_)
    genre_colors = [GENRE_COLORS.get(g, "#888888") for g in genre_names]

    t0 = time.time()

    fig, ax = plt.subplots(figsize=(10, 8))
    for gid, gname in enumerate(genre_names):
        mask = df["genre_id"] == gid
        ax.scatter(coords[mask, 0], coords[mask, 1], c=[genre_colors[gid]], s=3,
                   label=gname, alpha=0.7, edgecolors="none")
    ax.set_title("Book Vector Map - Coloured by Genre")
    ax.legend(loc="best", fontsize=8, markerscale=0.5)
    ax.set_xticks([])
    ax.set_yticks([])
    plt.tight_layout()
    plt.savefig(config.DATA_DIR / "preview_genre.png", dpi=150)
    plt.close()

    fig, ax = plt.subplots(figsize=(10, 8))
    unique_coarse = sorted(set(coarse_labels))
    for cc in unique_coarse:
        mask = coarse_labels == cc
        ax.scatter(coords[mask, 0], coords[mask, 1], s=3, alpha=0.7, edgecolors="none")
    ax.set_title(f"Book Vector Map - Coloured by Coarse Cluster ({len(unique_coarse)} clusters)")
    ax.set_xticks([])
    ax.set_yticks([])
    plt.tight_layout()
    plt.savefig(config.DATA_DIR / "preview_cluster.png", dpi=150)
    plt.close()

    dt = time.time() - t0
    print(f"\n  Preview PNGs saved in {dt:.1f}s")


# ---------------------------------------------------------------------------
# Step 10: Report
# ---------------------------------------------------------------------------
def gate1_report(df: pd.DataFrame, coords: np.ndarray, fine_labels: np.ndarray,
                 coarse_labels: np.ndarray, neighbours: List[Dict], n_noise: int, n_fine: int,
                 n_dropped_lang: int) -> None:
    print("\n" + "=" * 60)
    print("GATE 1 REPORT")
    print("=" * 60)
    print(f"Total books: {len(df)}")
    print(f"Embeddings shape: {coords.shape}")
    print(f"Fine clusters: {n_fine}")
    print(f"Coarse clusters: {len(set(coarse_labels))}")
    print(f"Noise points (pre-reassignment): {n_noise}")
    print(f"Non-English books dropped: {n_dropped_lang}")
    print()
    print("Genre distribution:")
    genre_counts = df["genre"].value_counts()
    for g, c in genre_counts.items():
        print(f"  {g}: {c} ({100.0*c/len(df):.1f}%)")
    print()
    print(f"is_childrens=True: {df['is_childrens'].sum()} ({100.0*df['is_childrens'].sum()/len(df):.1f}%)")
    print()
    print(f"Neighbours computed: {len(neighbours)} books, top-{len(neighbours[0]['neighbours'])} each")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    embeddings, all_ids = load_embeddings()
    df = load_parquet_records()
    embeddings, df = join_and_sort(embeddings, all_ids, df)
    verify_alignment(df, embeddings, n=5)

    neighbour_sanity_check(df, embeddings)

    df, n_dropped_lang, lang_examples = language_detection(df)

    # Re-join embeddings after dropping rows (emb_row indices are now stale)
    # Rebuild: keep only rows that remain, remap emb_row
    emb_id_to_row = {wid: i for i, wid in enumerate(all_ids)}
    df = df[df["work_key"].isin(set(all_ids))].copy()
    df["emb_row"] = df["work_key"].map(emb_id_to_row)
    df = df.dropna(subset=["emb_row"])
    df["emb_row"] = df["emb_row"].astype(int)
    df = df.sort_values("popularity", ascending=False, kind="mergesort").reset_index(drop=True)
    sorted_emb_rows = df["emb_row"].values
    embeddings = embeddings[sorted_emb_rows]
    print(f"\nAfter language filtering: {len(df)} books, embeddings shape: {embeddings.shape}")

    verify_alignment(df, embeddings, n=3)

    df = assign_genres(df)

    coords, reducer_2d = umap_2d(embeddings)
    fine_labels, coarse_labels, clusterer, kmeans, reducer_10d, fine_centroids, n_noise, n_fine = cluster_books(embeddings, coords)
    labels_info = label_clusters(df, fine_labels, coarse_labels, coords)
    neighbours, removed_pairs = compute_neighbours(df, embeddings, n_final=8, n_candidates=20)
    save_models(reducer_2d, reducer_10d, clusterer, kmeans)
    save_previews(df, coords, coarse_labels)
    gate1_report(df, coords, fine_labels, coarse_labels, neighbours, n_noise, n_fine, n_dropped_lang)

    import pickle
    with open(MODELS_DIR / "gate1_intermediate.pkl", "wb") as f:
        pickle.dump({
            "df": df,
            "coords": coords,
            "fine_labels": fine_labels,
            "coarse_labels": coarse_labels,
            "neighbours": neighbours,
            "labels_info": labels_info,
            "removed_pairs": removed_pairs,
        }, f)
    print(f"\nIntermediate results saved to {MODELS_DIR / 'gate1_intermediate.pkl'}")


if __name__ == "__main__":
    main()


# ---------------------------------------------------------------------------
# Step 7: FAISS neighbours with near-duplicate removal
# ---------------------------------------------------------------------------
