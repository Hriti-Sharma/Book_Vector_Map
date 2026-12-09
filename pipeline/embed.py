"""
Phase 2a: Embed books (Stage A).

Reads data/parquet/books_*.parquet, builds embedding text per book:
    "{title} by {author}. {raw subjects}. {description truncated to ~1200 chars}"
(NOT including the derived genre, so genre rules can change without re-embedding.)

Language check:
  - Adds lang_source column: "description" or "title+subjects"
  - Runs lingua on title as extra signal; drops books where title is
    confidently non-English AND there is no English description.
  - Reports how many rely on subjects only.

Embedding:
  - Model: BAAI/bge-small-en-v1.5 (configurable via config.EMBEDDING_MODEL)
  - Device: CPU (config.EMBEDDING_DEVICE)
  - Normalised vectors, stored as float16 in chunked .npy files
  - Sorted by text length to reduce padding
  - Checkpoint every 5,000 rows, resumable

Usage (PowerShell, from D:\\BooksVM with venv activated):
  python pipeline\\embed.py
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path
from typing import List, Tuple

import pandas as pd
import numpy as np
import pyarrow.parquet as pq
from dotenv import load_dotenv
from lingua import Language, LanguageDetectorBuilder
from sentence_transformers import SentenceTransformer
from tqdm import tqdm

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

load_dotenv()

PARQUET_DIR = config.PARQUET_DIR
EMBEDDINGS_DIR = config.EMBEDDINGS_DIR
EMBEDDING_MODEL = config.EMBEDDING_MODEL
EMBEDDING_DEVICE = config.EMBEDDING_DEVICE
MAX_DESC_CHARS = config.MAX_DESCRIPTION_EMBED_CHARS
BATCH_SIZE = 64          # tuned for CPU speed
CHECKPOINT_EVERY = 5_000

# Language detector
_DETECTOR = LanguageDetectorBuilder.from_languages(Language.ENGLISH).build()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def load_all_parquet() -> list:
    """Load all Parquet files into a list of dicts."""
    records = []
    files = sorted(PARQUET_DIR.glob("books_*.parquet"))
    if not files:
        print(f"ERROR: No Parquet files found in {PARQUET_DIR}")
        sys.exit(1)
    print(f"Loading {len(files)} Parquet file(s) from {PARQUET_DIR}")
    for f in files:
        t = pq.read_table(f)
        df = t.to_pandas()
        for _, row in df.iterrows():
            records.append({
                "work_key": str(row["work_key"]),
                "title": str(row["title"]) if pd.notna(row["title"]) else "",
                "author": str(row["author"]) if pd.notna(row["author"]) else "",
                "year": int(row["year"]) if pd.notna(row["year"]) else None,
                "genre": str(row["genre"]) if pd.notna(row["genre"]) else "Other",
                "subjects": list(row["subjects"]) if row["subjects"] is not None and len(row["subjects"]) > 0 else [],
                "description": str(row["description"]) if pd.notna(row["description"]) else "",
                "cover_id": int(row["cover_id"]) if pd.notna(row["cover_id"]) else None,
                "popularity": int(row["popularity"]) if pd.notna(row["popularity"]) else 0,
            })
    print(f"Loaded {len(records):,} records")
    return records


def build_embedding_text(record: dict) -> str:
    """Build text for embedding: title, subjects, description (NO genre)."""
    title = record["title"]
    author = record["author"]
    subjects = record["subjects"]
    desc = record["description"]
    desc_trunc = desc[:MAX_DESC_CHARS] if desc else ""
    subjects_str = ", ".join(subjects) if subjects else ""
    parts = []
    if title:
        parts.append(f"{title} by {author}" if author else title)
    if subjects_str:
        parts.append(subjects_str)
    if desc_trunc:
        parts.append(desc_trunc)
    return ". ".join(parts)


def detect_lang_info(description: str, title: str, subjects: List[str]) -> Tuple[str, str, bool]:
    """
    Detect language. Returns (lang_source, detected_lang, is_english).

    lang_source: "description" if description used, else "title+subjects"
    detected_lang: lingua language name or "unknown"
    is_english: True if confidently English
    """
    subjects_str = " ".join(subjects) if subjects else ""

    if description and len(description.strip()) >= 5:
        lang = _DETECTOR.detect_language_of(description)
        if lang is not None:
            conf = _DETECTOR.compute_language_confidence(description, lang)
            if lang == Language.ENGLISH and conf >= 0.6:
                return "description", lang.name, True
            # Not confident English on description; fall through to title+subjects
    # Fall back to title + subjects
    combined = (title or "") + " " + subjects_str
    if combined.strip():
        lang = _DETECTOR.detect_language_of(combined)
        if lang is not None:
            conf = _DETECTOR.compute_language_confidence(combined, lang)
            if lang == Language.ENGLISH and conf >= 0.6:
                return "title+subjects", lang.name, True
            return "title+subjects", lang.name, False
    return "title+subjects", "unknown", False


def title_confidently_non_english(title: str) -> Tuple[bool, str]:
    """Return (is_confidently_non_english, detected_lang_name)."""
    if not title or len(title.strip()) < 5:
        return False, ""
    lang = _DETECTOR.detect_language_of(title)
    if lang is not None and lang != Language.ENGLISH:
        conf = _DETECTOR.compute_language_confidence(title, lang)
        if conf >= 0.7:  # high confidence non-English title
            return True, lang.name
    return False, ""


def find_near_duplicates(records: list, n: int = 5) -> List[Tuple[dict, dict]]:
    """Find records with near-duplicate normalised title+author."""
    from collections import defaultdict

    def norm(title: str, author: str) -> str:
        combined = (title + "||" + author).lower()
        combined = re.sub(r"[^a-z0-9]+", "", combined)
        return combined

    groups: dict = defaultdict(list)
    for r in records:
        groups[norm(r["title"], r["author"])].append(r)
    dupes = [(g[0], g[1]) for g in groups.values() if len(g) > 1]
    return dupes[:n]


def genre_tuning_analysis(records: list):
    """Print subject frequency for genre-tuning insights."""
    from collections import Counter

    other_subjects = Counter()
    lit_subjects = Counter()
    selfhelp_subjects = Counter()

    for r in records:
        g = r["genre"]
        for s in r["subjects"]:
            if g == "Other":
                other_subjects[s] += 1
            elif g == "Literary Fiction":
                lit_subjects[s] += 1
            elif g == "Self-Help":
                selfhelp_subjects[s] += 1

    print("\n--- Genre Tuning Analysis ---")
    print(f"\nTop 100 subjects among 'Other' books ({sum(other_subjects.values())} total subject occurrences):")
    for subj, cnt in other_subjects.most_common(100):
        print(f"  {cnt:4d}  {subj}")

    print(f"\nTop 30 subjects among 'Literary Fiction' books ({sum(lit_subjects.values())} total):")
    for subj, cnt in lit_subjects.most_common(30):
        print(f"  {cnt:4d}  {subj}")

    print(f"\nTop 30 subjects among 'Self-Help' books ({sum(selfhelp_subjects.values())} total):")
    for subj, cnt in selfhelp_subjects.most_common(30):
        print(f"  {cnt:4d}  {subj}")

    print("\n--- Proposed Genre Bucket Changes ---")
    print("Current genres: " + ", ".join(config.GENRES))
    print("Proposed additions: Non-fiction/Biography, Children's, Religion & Philosophy, Poetry & Drama, Business")
    print("Proposed merge: Literary Fiction -> General Fiction (broader bucket)")
    print("These rules can be applied after embedding without re-embedding.")


# ---------------------------------------------------------------------------
# Embedding with checkpointing
# ---------------------------------------------------------------------------
class EmbeddingCheckpointer:
    """Manages checkpointed .npy embedding files."""

    def __init__(self, out_dir: Path, model_name: str):
        self.out_dir = out_dir
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.model_name = model_name
        self.buffer: List[np.ndarray] = []
        self.buffer_ids: List[str] = []
        # Determine next chunk index from existing files (for resume)
        existing = sorted(out_dir.glob(f"embeddings_*_chunk_*.npy"))
        self.chunk_idx = len(existing)

    def _chunk_path(self) -> Path:
        safe_model = self.model_name.replace("/", "_").replace("\\", "_")
        return self.out_dir / f"embeddings_{safe_model}_chunk_{self.chunk_idx:03d}.npy"

    def add(self, embedding: np.ndarray, work_key: str):
        self.buffer.append(embedding)
        self.buffer_ids.append(work_key)
        if len(self.buffer) >= CHECKPOINT_EVERY:
            self.flush()

    def flush(self):
        if not self.buffer:
            return
        arr = np.vstack(self.buffer).astype(np.float16)
        path = self._chunk_path()
        np.save(path, arr)
        ids_path = path.with_suffix(".ids.json")
        with open(ids_path, "w", encoding="utf-8") as f:
            json.dump(self.buffer_ids, f)
        print(f"  [checkpoint] Wrote {path.name} ({len(self.buffer)} rows)")
        self.buffer = []
        self.buffer_ids = []
        self.chunk_idx += 1

    def finish(self):
        self.flush()
        id_files = sorted(self.out_dir.glob("*.ids.json"))
        all_ids = []
        for idf in id_files:
            with open(idf, "r", encoding="utf-8") as f:
                all_ids.extend(json.load(f))
        master = self.out_dir / "all_ids.json"
        with open(master, "w", encoding="utf-8") as f:
            json.dump(all_ids, f)
        print(f"  [finish] Master id index: {master.name} ({len(all_ids)} ids)")


def embed_records(
    records: list,
    model: SentenceTransformer,
    checkpointer: EmbeddingCheckpointer,
) -> None:
    """Embed all records, sorted by text length, with checkpointing."""
    texts = []
    for r in records:
        texts.append(build_embedding_text(r))
    lengths = [len(t) for t in texts]
    order = sorted(range(len(texts)), key=lambda i: lengths[i])

    total = len(order)
    print(f"\nEmbedding {total:,} texts (batch_size={BATCH_SIZE}, device={EMBEDDING_DEVICE})")

    # Time the first 1,000
    warmup_n = min(1_000, total)
    warmup_texts = [texts[i] for i in order[:warmup_n]]
    t0 = time.time()
    _ = model.encode(warmup_texts, batch_size=BATCH_SIZE, convert_to_numpy=True, show_progress_bar=False)
    warmup_dt = time.time() - t0
    per_text = warmup_dt / warmup_n
    est_50k = per_text * 50_000
    est_500k = per_text * 500_000
    print(f"  Warmup: {warmup_n} texts in {warmup_dt:.1f}s ({per_text*1000:.1f} ms/text)")
    print(f"  Estimated runtime: 50k ≈ {est_50k:.0f}s ({est_50k/60:.1f} min), "
          f"500k ≈ {est_500k:.0f}s ({est_500k/60:.1f} min)")
    print()

    # Resume: filter out already-embedded ids
    already_done = set()
    all_ids_file = checkpointer.out_dir / "all_ids.json"
    if all_ids_file.exists():
        with open(all_ids_file, "r", encoding="utf-8") as f:
            already_done = set(json.load(f))
    else:
        # Read individual chunk .ids.json files for partial resume
        for idf in sorted(checkpointer.out_dir.glob("embeddings_*_chunk_*.ids.json")):
            with open(idf, "r", encoding="utf-8") as f:
                already_done.update(json.load(f))
    if already_done:
        print(f"  {len(already_done):,} ids already embedded")
        records = [r for r in records if r["work_key"] not in already_done]
        texts = [build_embedding_text(r) for r in records]
        lengths = [len(t) for t in texts]
        order = sorted(range(len(texts)), key=lambda i: lengths[i])
        total = len(order)
        print(f"  {total:,} texts remaining to embed")

    pbar = tqdm(total=total, desc="embedding", unit=" texts")
    for i in range(0, total, BATCH_SIZE):
        batch_idx = order[i:i + BATCH_SIZE]
        batch_texts = [texts[j] for j in batch_idx]
        batch_keys = [records[j]["work_key"] for j in batch_idx]
        embs = model.encode(batch_texts, batch_size=BATCH_SIZE, convert_to_numpy=True,
                            show_progress_bar=False, normalize_embeddings=True)
        for emb, wk in zip(embs, batch_keys):
            checkpointer.add(emb, wk)
        pbar.update(len(batch_idx))
    pbar.close()
    checkpointer.finish()


def sanity_check_neighbours(records: list, embeddings_dir: Path, model_name: str):
    """For 5 well-known books, print their 5 nearest neighbours by cosine similarity."""
    import faiss

    safe_model = model_name.replace("/", "_").replace("\\", "_")
    chunk_files = sorted(embeddings_dir.glob(f"embeddings_{safe_model}_chunk_*.npy"))
    if not chunk_files:
        print("No embedding chunks found for sanity check.")
        return

    all_embs = []
    all_ids = []
    for cf in chunk_files:
        arr = np.load(cf).astype(np.float32)
        all_embs.append(arr)
        idf = cf.with_suffix(".ids.json")
        with open(idf, "r", encoding="utf-8") as f:
            ids = json.load(f)
        all_ids.extend(ids)

    if not all_embs:
        return
    embs = np.vstack(all_embs).astype(np.float32)
    index = faiss.IndexFlatIP(embs.shape[1])
    index.add(embs)

    id_to_idx = {wk: i for i, wk in enumerate(all_ids)}

    well_known = ["1984", "Pride and Prejudice", "Dune", "Harry Potter", "The Hobbit"]
    print("\n--- Sanity Check: Nearest Neighbours ---")
    for title_substr in well_known:
        matches = [r for r in records if title_substr.lower() in r["title"].lower()]
        if not matches:
            continue
        r = matches[0]
        wk = r["work_key"]
        if wk not in id_to_idx:
            continue
        q_idx = id_to_idx[wk]
        q_emb = embs[q_idx:q_idx+1]
        scores, idxs = index.search(q_emb, 6)
        print(f"\nQuery: {r['title']} by {r['author']} [{r['genre']}]")
        for s, idx in zip(scores[0], idxs[0]):
            if idx == q_idx:
                continue
            nb_wk = all_ids[idx]
            nb = next((x for x in records if x["work_key"] == nb_wk), None)
            if nb:
                print(f"  {float(s):.3f}  {nb['title']} by {nb['author']} [{nb['genre']}]")


def main() -> None:
    records = load_all_parquet()

    print("\n--- Duplicate Check ---")
    near_dupes = find_near_duplicates(records, n=5)
    if near_dupes:
        print(f"Found {len(near_dupes)} near-duplicate title+author pairs (first 5):")
        for a, b in near_dupes:
            print(f"  '{a['title']}' by {a['author']}  <->  '{b['title']}' by {b['author']}")
    else:
        print("No near-duplicate title+author pairs found (dedup already applied in fetch_books.py).")

    print("\n--- Language Detection ---")
    lang_source_counts = {"description": 0, "title+subjects": 0}
    title_non_english_drop = 0
    kept_records = []
    for r in records:
        lang_source, detected_lang, is_eng = detect_lang_info(r["description"], r["title"], r["subjects"])
        r["lang_source"] = lang_source
        lang_source_counts[lang_source] += 1

        title_non_en, title_lang = title_confidently_non_english(r["title"])
        if title_non_en and not (r["description"] and len(r["description"].strip()) >= 5):
            title_non_english_drop += 1
            continue

        if not is_eng:
            continue

        kept_records.append(r)

    print(f"lang_source=description: {lang_source_counts['description']:,}")
    print(f"lang_source=title+subjects: {lang_source_counts['title+subjects']:,}")
    print(f"Dropped (confidently non-English title, no English desc): {title_non_english_drop:,}")
    print(f"Kept after language filter: {len(kept_records):,}")

    genre_tuning_analysis(kept_records)

    print("\n--- Embedding ---")
    model = SentenceTransformer(EMBEDDING_MODEL, device=EMBEDDING_DEVICE)
    checkpointer = EmbeddingCheckpointer(EMBEDDINGS_DIR, EMBEDDING_MODEL)
    embed_records(kept_records, model, checkpointer)

    sanity_check_neighbours(kept_records, EMBEDDINGS_DIR, EMBEDDING_MODEL)

    print("\nPhase 2a complete. Embeddings in:", EMBEDDINGS_DIR)


if __name__ == "__main__":
    main()
