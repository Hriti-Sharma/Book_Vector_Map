"""
Phase 2b Gate 2: Export for web (output to data/web/).

Reads the cleaned books from the Gate 1 intermediate pickle and exports:
- coords.f32, meta arrays, detail shards, search index, cluster labels,
  quantised embeddings, manifest.json

Usage (PowerShell, from D:\\BooksVM with venv activated):
  python pipeline\\export_for_web.py
"""

from __future__ import annotations

import argparse
import json
import os
import pickle
import re
import struct
import time
import zlib
from pathlib import Path
from typing import Dict, List

import faiss
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from dotenv import load_dotenv

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

load_dotenv()

PARQUET_DIR = config.PARQUET_DIR
EMBEDDINGS_DIR = config.EMBEDDINGS_DIR
MODELS_DIR = config.DATA_DIR / "models"
WEB_DIR = config.DATA_DIR / "web"
WEB_DIR.mkdir(parents=True, exist_ok=True)

SHARD_SIZE = 5000


def load_intermediate() -> Dict:
    pkl_path = MODELS_DIR / "gate1_intermediate.pkl"
    with open(pkl_path, "rb") as f:
        data = pickle.load(f)
    return data


def clean_titles_authors(df):
    """Collapse all whitespace in titles/authors to single spaces and remove exactly repeated titles.

    Returns (df, n_title_ws_changed, n_author_ws_changed, n_dup_removed, examples).
    """
    import unicodedata

    def collapse(s):
        if s is None:
            return s
        return re.sub(r"\s+", " ", str(s)).strip()

    def remove_dup(s):
        """Remove exactly repeated title: 'X X' -> 'X'."""
        parts = s.split(" ")
        if len(parts) == 2 and parts[0] == parts[1] and parts[0] != "":
            return parts[0]
        return s

    n_title_ws = 0
    n_author_ws = 0
    n_dup = 0
    examples = []

    for idx in df.index:
        orig_title = df.at[idx, 'title']
        orig_author = df.at[idx, 'author']

        new_title = collapse(orig_title)
        new_author = collapse(orig_author)

        if new_title != orig_title:
            n_title_ws += 1
            if len(examples) < 10:
                examples.append(f"title: {repr(orig_title)} -> {repr(new_title)}")
        if new_author != orig_author:
            n_author_ws += 1
            if len(examples) < 10:
                examples.append(f"author: {repr(orig_author)} -> {repr(new_author)}")

        new_title = remove_dup(new_title)
        if new_title != orig_title and new_title != collapse(orig_title):
            n_dup += 1
            if len(examples) < 10:
                examples.append(f"dup title: {repr(orig_title)} -> {repr(new_title)}")

        df.at[idx, 'title'] = new_title
        df.at[idx, 'author'] = new_author

    return df, n_title_ws, n_author_ws, n_dup, examples[:10]


def export_coords(df, coords) -> str:
    out_path = WEB_DIR / "coords.f32"
    t0 = time.time()
    with open(out_path, "wb") as f:
        for i in range(len(df)):
            f.write(struct.pack("<ff", float(coords[i, 0]), float(coords[i, 1])))
    dt = time.time() - t0
    size = out_path.stat().st_size
    print(f"  coords.f32: {size / 1e6:.2f} MB ({dt:.1f}s)")
    return str(out_path)


def export_meta(df, fine_labels, coarse_labels) -> Dict:
    t0 = time.time()

    genre_names = sorted(df['genre'].unique())
    genre_to_id = {g: i for i, g in enumerate(genre_names)}

    genre_ids = np.array([genre_to_id[g] for g in df['genre']], dtype=np.uint8)
    coarse_clusters = np.array(coarse_labels, dtype=np.uint16)
    fine_clusters = np.array(fine_labels, dtype=np.uint16)

    years = []
    for y in df['year']:
        try:
            years.append(int(y) if pd.notna(y) else -1)
        except Exception:
            years.append(-1)
    years_arr = np.array(years, dtype=np.int16)

    popularity = np.array(df['popularity'].values, dtype=np.uint32)

    meta_dir = WEB_DIR / "meta"
    meta_dir.mkdir(exist_ok=True)

    arrays = {
        "genre_id": genre_ids,
        "coarse_cluster": coarse_clusters,
        "fine_cluster": fine_clusters,
        "year": years_arr,
        "popularity": popularity,
    }

    for name, arr in arrays.items():
        path = meta_dir / f"{name}.bin"
        arr.tofile(path)

    genre_colors = {}
    GENRE_COLORS_LOCAL = {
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
    for g in genre_names:
        genre_colors[g] = GENRE_COLORS_LOCAL.get(g, "#888888")

    meta_json = {
        "genre_names": genre_names,
        "genre_ids": genre_to_id,
        "genre_colors": genre_colors,
        "num_books": len(df),
        "num_genres": len(genre_names),
        "num_coarse_clusters": int(coarse_clusters.max()) + 1,
        "num_fine_clusters": int(fine_clusters.max()) + 1,
    }

    with open(meta_dir / "meta.json", "w") as f:
        json.dump(meta_json, f, indent=2)

    dt = time.time() - t0
    total_size = sum((meta_dir / f"{name}.bin").stat().st_size for name in arrays)
    total_size += (meta_dir / "meta.json").stat().st_size
    print(f"  meta arrays: {total_size / 1e6:.2f} MB ({dt:.1f}s)")

    return meta_json


def export_shards(df, neighbours_map) -> Dict:
    t0 = time.time()

    shard_dir = WEB_DIR / "shards"
    shard_dir.mkdir(exist_ok=True)

    id_to_row = {}
    shard_files = []

    for shard_idx in range(0, len(df), SHARD_SIZE):
        shard_num = shard_idx // SHARD_SIZE
        shard_df = df.iloc[shard_idx:shard_idx + SHARD_SIZE]
        shard_path = shard_dir / f"shard_{shard_num:03d}.json"

        shard_data = []
        for _, r in shard_df.iterrows():
            wk = r['work_key']
            neighbours = neighbours_map.get(wk, {}).get('neighbours', [])

            subjects = list(r['subjects']) if hasattr(r['subjects'], '__iter__') else []
            if not isinstance(subjects, list):
                subjects = []
            subjects = [str(s) for s in subjects][:8]

            blurb = str(r['description']) if pd.notna(r['description']) else ""
            blurb = blurb[:200]

            cover_id = r['cover_id'] if pd.notna(r['cover_id']) else None

            shard_data.append({
                "id": wk,
                "title": r['title'],
                "author": r['author'],
                "year": int(r['year']) if pd.notna(r['year']) else None,
                "genre": r['genre'],
                "blurb": blurb,
                "subjects": subjects,
                "cover_id": cover_id,
                "neighbours": neighbours,
            })

        with open(shard_path, "w") as f:
            json.dump(shard_data, f)

        for entry in shard_data:
            id_to_row[entry['id']] = len(shard_files) * SHARD_SIZE + shard_data.index(entry)

        shard_files.append(shard_path.name)

    index_path = WEB_DIR / "index.json"
    with open(index_path, "w") as f:
        json.dump(id_to_row, f)

    dt = time.time() - t0
    total_size = sum((shard_dir / f).stat().st_size for f in shard_files)
    total_size += index_path.stat().st_size
    print(f"  shards ({len(shard_files)} files): {total_size / 1e6:.2f} MB ({dt:.1f}s)")

    return {"shard_files": shard_files, "id_to_row": id_to_row}


def normalize_key(text):
    """Normalize a text key for search prefix lookup.

    Rules (must match the page-side normalization in web/index.html):
    1. Lowercase
    2. Strip leading articles: "the ", "a ", "an "
    3. Strip non-alphanumeric characters
    4. Unicode NFKD to ASCII where possible
    5. Fall back to "__" for anything non-Latin / non-ASCII
    6. Take first 2 chars, pad with "_" if shorter
    """
    import unicodedata

    if not text:
        return "__"

    s = str(text).lower().strip()

    # Strip leading articles
    for article in ("the ", "a ", "an "):
        if s.startswith(article):
            s = s[len(article):]
            break

    # NFKD -> ASCII (strip accents/diacritics)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if ord(c) < 128)

    # Keep only alphanumeric
    s = "".join(c for c in s if c.isalnum())

    if not s:
        return "__"

    # First 2 chars, pad with "_" if shorter
    key = s[:2]
    if len(key) < 2:
        key = key + "_" * (2 - len(key))

    return key


def export_search_index(df) -> str:
    t0 = time.time()

    search_dir = WEB_DIR / "search"
    search_dir.mkdir(exist_ok=True)

    # Clear old search files
    for old_f in search_dir.glob("*.json"):
        old_f.unlink()

    # Build id -> row mapping from dataframe order
    id_to_row = {r['work_key']: i for i, (_, r) in enumerate(df.iterrows())}

    prefix_index = {}
    for _, r in df.iterrows():
        title_key = normalize_key(r['title'])
        author_key = normalize_key(r['author'])
        row = id_to_row[r['work_key']]
        for key in (title_key, author_key):
            if key not in prefix_index:
                prefix_index[key] = []
            # Avoid duplicate entries for same id+key
            if not any(e['id'] == r['work_key'] for e in prefix_index[key]):
                prefix_index[key].append({
                    "id": r['work_key'],
                    "title": r['title'],
                    "author": r['author'],
                    "row": row,
                })

    for prefix, entries in prefix_index.items():
        path = search_dir / f"{prefix}.json"
        with open(path, "w") as f:
            json.dump(entries, f)

    dt = time.time() - t0
    total_size = sum((search_dir / f).stat().st_size for f in search_dir.iterdir() if f.is_file())
    print(f"  search index ({len(prefix_index)} prefixes): {total_size / 1e6:.2f} MB ({dt:.1f}s)")
    return str(search_dir)


def export_cluster_labels(labels_info) -> str:
    t0 = time.time()

    out = {
        "coarse": {
            "centroids": labels_info["coarse_centroids_2d"],
            "labels": labels_info["coarse_labels"],
            "examples": labels_info["coarse_examples"],
        },
        "fine": {
            "centroids": labels_info["fine_centroids_2d"],
            "labels": labels_info["fine_labels"],
            "examples": labels_info["fine_examples"],
        },
    }

    out_path = WEB_DIR / "cluster_labels.json"
    with open(out_path, "w") as f:
        json.dump(out, f)

    dt = time.time() - t0
    size = out_path.stat().st_size
    print(f"  cluster_labels.json: {size / 1e6:.2f} MB ({dt:.1f}s)")
    return str(out_path)


def export_embeddings_q8() -> str:
    t0 = time.time()

    all_ids_path = EMBEDDINGS_DIR / 'all_ids.json'
    with open(all_ids_path) as f:
        all_ids = json.load(f)

    chunk_files = sorted(EMBEDDINGS_DIR.glob('embeddings_*_chunk_*.npy'))
    all_embs = []
    for cf in chunk_files:
        arr = np.load(cf).astype(np.float32)
        all_embs.append(arr)
    all_embs = np.vstack(all_embs)

    max_abs = np.max(np.abs(all_embs))
    scale = max_abs / 127.0
    quantised = np.round(all_embs / scale).astype(np.int8)

    out_path = WEB_DIR / "embeddings_q8.bin"
    with open(out_path, "wb") as f:
        f.write(struct.pack("<f", scale))
        f.write(struct.pack("<ii", quantised.shape[0], quantised.shape[1]))
        quantised.tofile(f)

    ids_path = WEB_DIR / "embeddings_q8_ids.json"
    with open(ids_path, "w") as f:
        json.dump(all_ids, f)

    dt = time.time() - t0
    size = out_path.stat().st_size
    ids_size = ids_path.stat().st_size
    print(f"  embeddings_q8.bin: {size / 1e6:.2f} MB ({dt:.1f}s)")
    print(f"  embeddings_q8_ids.json: {ids_size / 1e6:.2f} MB")

    return str(out_path)


def export_manifest(file_info) -> str:
    t0 = time.time()

    manifest = {
        "version": "v1",
        "num_books": file_info["num_books"],
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "files": file_info["files"],
        "total_size_mb": round(file_info["total_size_mb"], 2),
    }

    out_path = WEB_DIR / "manifest.json"
    with open(out_path, "w") as f:
        json.dump(manifest, f, indent=2)

    dt = time.time() - t0
    print(f"  manifest.json: written ({dt:.1f}s)")
    return str(out_path)


def main() -> None:
    import pandas as pd

    parser = argparse.ArgumentParser(description="Gate 2: Export for web")
    parser.add_argument("--only-text", action="store_true", default=True,
                        help="Only write shards and search index (default: on)")
    parser.add_argument("--no-only-text", action="store_false", dest="only_text",
                        help="Write all outputs including coords, meta, embeddings")
    args = parser.parse_args()
    only_text = args.only_text

    print("=" * 60)
    print("GATE 2: Export for web")
    print("=" * 60)

    data = load_intermediate()
    df = data["df"]
    coords = data["coords"]
    neighbours = data["neighbours"]
    labels_info = data["labels_info"]
    fine_labels = data["fine_labels"]
    coarse_labels = data["coarse_labels"]

    print(f"Loaded {len(df)} books from intermediate results")

    # Q2: Clean titles/authors - collapse whitespace, remove duplicate titles
    df, n_title_ws, n_author_ws, n_dup, examples = clean_titles_authors(df)
    print(f"Title whitespace collapsed: {n_title_ws}")
    print(f"Author whitespace collapsed: {n_author_ws}")
    print(f"Duplicate titles removed: {n_dup}")
    print("Examples:")
    for ex in examples:
        print("  " + ex.encode("ascii", errors="replace").decode("ascii"))

    # Q-1: Protect frozen files - record coords.f32 hash before any export
    coords_path = WEB_DIR / "coords.f32"
    if coords_path.exists():
        import hashlib
        h_before = hashlib.sha256()
        with open(coords_path, "rb") as f:
            h_before.update(f.read())
        coords_hash_before = h_before.hexdigest().upper()
        print(f"\ncoords.f32 hash BEFORE: {coords_hash_before}")
    else:
        coords_hash_before = None
        print("\ncoords.f32 does not exist yet (first run)")

    neighbours_map = {n['id']: n for n in neighbours}

    if only_text:
        print("\n--- ONLY-TEXT mode: writing shards and search index only ---")
    else:
        file_info = {"files": {}, "total_size_mb": 0, "num_books": len(df)}

        print("\n--- coords.f32 ---")
        path = export_coords(df, coords)
        size = Path(path).stat().st_size
        file_info["files"]["coords.f32"] = size
        file_info["total_size_mb"] += size / 1e6

        print("\n--- meta arrays ---")
        meta_json = export_meta(df, fine_labels, coarse_labels)
        meta_dir = WEB_DIR / "meta"
        for name in ["genre_id", "coarse_cluster", "fine_cluster", "year", "popularity"]:
            p = meta_dir / f"{name}.bin"
            file_info["files"][f"meta/{name}.bin"] = p.stat().st_size
            file_info["total_size_mb"] += p.stat().st_size / 1e6
        p = meta_dir / "meta.json"
        file_info["files"]["meta/meta.json"] = p.stat().st_size
        file_info["total_size_mb"] += p.stat().st_size / 1e6

    print("\n--- detail shards ---")
    shard_info = export_shards(df, neighbours_map)
    shard_dir = WEB_DIR / "shards"
    if not only_text:
        for f in shard_info["shard_files"]:
            p = shard_dir / f
            file_info["files"][f"shards/{f}"] = p.stat().st_size
            file_info["total_size_mb"] += p.stat().st_size / 1e6
        p = WEB_DIR / "index.json"
        file_info["files"]["index.json"] = p.stat().st_size
        file_info["total_size_mb"] += p.stat().st_size / 1e6

    print("\n--- search index ---")
    search_dir = export_search_index(df)
    if not only_text:
        for f in Path(search_dir).iterdir():
            if f.is_file():
                file_info["files"][f"search/{f.name}"] = f.stat().st_size
                file_info["total_size_mb"] += f.stat().st_size / 1e6

    if not only_text:
        print("\n--- cluster labels ---")
        path = export_cluster_labels(labels_info)
        size = Path(path).stat().st_size
        file_info["files"]["cluster_labels.json"] = size
        file_info["total_size_mb"] += size / 1e6

        print("\n--- quantised embeddings ---")
        path = export_embeddings_q8()
        size = Path(path).stat().st_size
        file_info["files"]["embeddings_q8.bin"] = size
        file_info["total_size_mb"] += size / 1e6
        p = WEB_DIR / "embeddings_q8_ids.json"
        file_info["files"]["embeddings_q8_ids.json"] = p.stat().st_size
        file_info["total_size_mb"] += p.stat().st_size / 1e6

        print("\n--- manifest ---")
        path = export_manifest(file_info)

    # Q-1: Check coords.f32 hash after export
    if coords_path.exists():
        h_after = hashlib.sha256()
        with open(coords_path, "rb") as f:
            h_after.update(f.read())
        coords_hash_after = h_after.hexdigest().upper()
        print(f"\ncoords.f32 hash AFTER:  {coords_hash_after}")
        if coords_hash_before is not None and coords_hash_before != coords_hash_after:
            print("ERROR: coords.f32 hash changed! Stopping immediately.")
            return 1
        elif coords_hash_before is None:
            print("coords.f32 was created (first run) - hash recorded for future checks.")
        else:
            print("coords.f32 hash unchanged - frozen files protected.")
    else:
        print("\nWARNING: coords.f32 does not exist after export.")

    if not only_text:
        print(f"\n{'=' * 60}")
        print("GATE 2 COMPLETE")
        print(f"{'=' * 60}")
        print(f"Total books: {len(df)}")
        print(f"Total output size: {file_info['total_size_mb']:.2f} MB")
        print(f"Output directory: {WEB_DIR}")
        print()
        print("File sizes:")
        for name, size in sorted(file_info["files"].items(), key=lambda x: -x[1]):
            print(f"  {name}: {size / 1e6:.2f} MB")

        print("\nGzipped sizes (top files):")
        for name, size in sorted(file_info["files"].items(), key=lambda x: -x[1])[:10]:
            p = WEB_DIR / name
            if p.exists():
                with open(p, "rb") as f_in:
                    data = f_in.read()
                gz_size = len(zlib.compress(data, 9))
                print(f"  {name}: {gz_size / 1e6:.2f} MB gzipped ({100 * gz_size / size:.1f}% of raw)")

    print()