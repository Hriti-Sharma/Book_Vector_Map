"""
Phase 1: Collect books from Open Library bulk dumps (Stage A).

Strategy (Stage A, no editions dump):
  Pass 1: Stream ratings dump -> popularity per work key -> keep TOP CANDIDATE_LIMIT works.
  Pass 2: Stream works dump, retain only candidate work keys, extract fields.
  Pass 3: Stream authors dump -> key->name map.
  Then: filter usable text, deduplicate, assign genre, lingua language detection,
        take TOP N by popularity, write Parquet in chunks.

The editions-based English-edition filter is optional (--use-editions) and NOT run
by default; it is kept for Stage C.

Usage (PowerShell, from D:\\BooksVM with venv activated):
  python pipeline\\fetch_books.py --limit 50000 --candidate-limit 150000
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Set, Tuple

import requests
from dotenv import load_dotenv
from lingua import Language, LanguageDetectorBuilder
from tqdm import tqdm

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

load_dotenv()

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
PARQUET_CHUNK_ROWS = 10_000
MIN_DESCRIPTION_LEN = config.MIN_DESCRIPTION_LEN
MIN_SUBJECTS = config.MIN_SUBJECTS
DEFAULT_CANDIDATE_LIMIT = 150_000
DEFAULT_LANG_CONFIDENCE_THRESHOLD = 0.6
# aria2c executable path: resolved at download time, not import time.
_ARIA2C_DEFAULT = r"D:\BooksVM\tools\aria2\aria2-1.37.0-win-64bit-build1\aria2c.exe"


def resolve_aria2c() -> str:
    """Resolve the aria2c executable path at download time.

    Resolution priority:
    1. If ARIA2C environment variable is set, validate that configured executable.
    2. Otherwise, find aria2c on PATH.
    3. Otherwise, use the original developer path only if it exists.
    4. Otherwise, raise a clear FileNotFoundError.

    Importing pipeline.fetch_books succeeds regardless; the error is raised
    only when the downloader actually attempts to use aria2c.
    """
    _env = os.getenv("ARIA2C")
    if _env:
        if shutil.which(_env):
            return _env
        if os.path.isfile(_env):
            return _env
        raise FileNotFoundError(
            f"ARIA2C environment variable points to '{_env}', "
            "but the executable was not found and is not on PATH. "
            "Set ARIA2C to a valid aria2c executable path, or ensure aria2c is on PATH."
        )
    _path = shutil.which("aria2c")
    if _path:
        return _path
    if os.path.isfile(_ARIA2C_DEFAULT):
        return _ARIA2C_DEFAULT
    raise FileNotFoundError(
        "aria2c executable not found. "
        "Install aria2c, add it to PATH, or set the ARIA2C environment variable "
        "to a valid aria2c executable path."
    )

# ---------------------------------------------------------------------------
# Disk space
# ---------------------------------------------------------------------------
def free_space_gb(path: str) -> float:
    total, used, free = shutil.disk_usage(path)
    return free / (1024 ** 3)


def warn_if_low_disk(gb_warning: float = 20.0) -> None:
    free = free_space_gb(str(config.DATA_DIR))
    print(f"Free disk on {config.DATA_DIR}: {free:.1f} GB")
    if free < gb_warning:
        print(f"WARNING: less than {gb_warning} GB free. Consider freeing space.")
        resp = input("Continue anyway? (y/N): ").strip().lower()
        if resp != "y":
            print("Aborted by user.")
            sys.exit(1)
# Language detector
_DETECTOR = LanguageDetectorBuilder.from_languages(Language.ENGLISH).build()


# ---------------------------------------------------------------------------
# Download via aria2c (8 parallel connections, resume)
# ---------------------------------------------------------------------------
def download_with_aria2c(url: str, dest: Path, log_speed_every: int = 60) -> None:
    """Download `url` to `dest` using aria2c with 8 connections and resume.
    Always calls aria2c; the -c flag resumes partial downloads and skips
    complete ones."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    aria2c_path = resolve_aria2c()

    if dest.exists():
        existing = dest.stat().st_size
        print(f"  [resume] {dest.name} ({existing / 1e6:.1f} MB on disk)")

    cmd = [
        aria2c_path,
        "-x", "8",
        "-s", "8",
        "-c",
        "--dir", str(dest.parent),
        "--out", dest.name,
        "--summary-interval", str(log_speed_every),
        "--console-log-level", "info",
        url,
    ]

    print(f"  [download] {dest.name} via aria2c (-x 8 -s 8 -c)")
    print(f"  Command: {' '.join(cmd)}")
    t0 = time.time()

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    last_speed_log = t0
    for line in proc.stdout:  # type: ignore[union-attr]
        line = line.rstrip()
        if not line:
            continue
        now = time.time()
        if now - last_speed_log >= log_speed_every:
            if "B/s" in line or "KiB/s" in line or "MiB/s" in line:
                print(f"  [speed] {line}")
            last_speed_log = now

    proc.wait()
    dt = time.time() - t0

    if proc.returncode != 0:
        raise RuntimeError(f"aria2c failed with code {proc.returncode} for {url}")

    print(f"  [done] {dest.name} in {dt:.1f}s")


def download_all_dumps(user_agent: str, skip_editions: bool = True) -> Dict[str, Path]:
    """Download works, authors, ratings (and optionally editions) via aria2c."""
    dump_urls = {}
    for key, fname in config.OL_DUMP_FILES.items():
        if skip_editions and key == "editions":
            print(f"  [skip] {key} ({fname}) -- editions dump skipped for Stage A")
            continue
        dump_urls[key] = f"{config.OL_DUMP_BASE}/{fname}"

    raw_paths: Dict[str, Path] = {}
    for name, url in dump_urls.items():
        dest = config.RAW_DIR / Path(url).name
        try:
            download_with_aria2c(url, dest)
            raw_paths[name] = dest
        except Exception as e:
            print(f"  ERROR downloading {name}: {e}")
            print(f"  URL: {url}")
            raise

    return raw_paths


# ---------------------------------------------------------------------------
# Streaming parsers
# ---------------------------------------------------------------------------
def parse_ratings(ratings_path: Path) -> Dict[str, int]:
    """Stream ratings dump, count ratings per work key. Return dict."""
    rating_counts: Dict[str, int] = {}
    n_lines = 0
    t0 = time.time()

    with gzip.open(ratings_path, "rt", encoding="utf-8", errors="replace") as f:
        pbar = tqdm(unit=" lines", desc="ratings", leave=False)
        for line in f:
            n_lines += 1
            pbar.update(1)
            line = line.rstrip("\n")
            if not line:
                continue
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            work_key = parts[0].strip()
            if work_key:
                rating_counts[work_key] = rating_counts.get(work_key, 0) + 1
        pbar.close()

    dt = time.time() - t0
    print(f"  [done] {len(rating_counts):,} works with ratings from {n_lines:,} lines ({dt:.1f}s)")
    return rating_counts


def stream_works_candidates(
    works_path: Path,
    candidate_keys: Set[str],
    out_path: Path,
) -> int:
    """
    Stream works dump, retain only records whose work_key is in candidate_keys.
    Write extracted records as JSONL. Return count.
    """
    if out_path.exists():
        n = sum(1 for _ in open(out_path, encoding="utf-8"))
        print(f"  [skip] candidate works already cached: {n:,} records")
        return n

    count = 0
    t0 = time.time()

    with gzip.open(works_path, "rt", encoding="utf-8", errors="replace") as fin, \
         open(out_path, "w", encoding="utf-8") as fout:
        pbar = tqdm(unit=" lines", desc="works", leave=False)
        for line in fin:
            pbar.update(1)
            line = line.rstrip("\n")
            if not line:
                continue
            parts = line.split("\t", 4)
            if len(parts) < 5:
                continue
            try:
                rec = json.loads(parts[4])
            except json.JSONDecodeError:
                continue

            work_key = rec.get("key", "")
            if work_key not in candidate_keys:
                continue

            title = rec.get("title") or ""
            authors = rec.get("authors", [])
            author_keys = []
            for a in authors:
                if isinstance(a, dict):
                    ak = a.get("author", {}).get("key") if isinstance(a.get("author"), dict) else a.get("key")
                    if ak:
                        author_keys.append(ak)

            first_publish_year = rec.get("first_publish_year")
            subjects = rec.get("subjects", [])
            if isinstance(subjects, list):
                subjects = [s for s in subjects if isinstance(s, str)]
            else:
                subjects = []

            description = rec.get("description")
            desc_text = ""
            if isinstance(description, dict):
                desc_text = description.get("value", "") or ""
            elif isinstance(description, str):
                desc_text = description

            covers = rec.get("covers", [])
            cover_id = covers[0] if isinstance(covers, list) and len(covers) > 0 else None

            out_rec = {
                "work_key": work_key,
                "title": title,
                "author_keys": author_keys,
                "first_publish_year": first_publish_year,
                "subjects": subjects,
                "description": desc_text,
                "cover_id": cover_id,
            }
            fout.write(json.dumps(out_rec, ensure_ascii=False) + "\n")
            count += 1

        pbar.close()

    dt = time.time() - t0
    print(f"  [done] {count:,} candidate works extracted ({dt:.1f}s)")
    return count


def stream_authors(authors_path: Path, out_path: Path) -> int:
    """Stream authors dump, build key->name map. Write JSON dict."""
    if out_path.exists():
        with open(out_path, "r", encoding="utf-8") as f:
            m = json.load(f)
        print(f"  [skip] author map already cached: {len(m):,} authors")
        return len(m)

    author_map: Dict[str, str] = {}
    t0 = time.time()

    with gzip.open(authors_path, "rt", encoding="utf-8", errors="replace") as f:
        pbar = tqdm(unit=" lines", desc="authors", leave=False)
        for line in f:
            pbar.update(1)
            line = line.rstrip("\n")
            if not line:
                continue
            parts = line.split("\t", 4)
            if len(parts) < 5:
                continue
            try:
                rec = json.loads(parts[4])
            except json.JSONDecodeError:
                continue
            key = rec.get("key", "")
            name = rec.get("name") or ""
            if key and name:
                author_map[key] = name
        pbar.close()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(author_map, f)

    dt = time.time() - t0
    print(f"  [done] {len(author_map):,} authors ({dt:.1f}s)")
    return len(author_map)


# ---------------------------------------------------------------------------
# Language detection
# ---------------------------------------------------------------------------
def detect_language_confidence(text: str) -> Tuple[Optional[Language], float]:
    """Return (detected_language, confidence) for text, or (None, 0.0) if undetectable."""
    if not text or len(text.strip()) < 5:
        return None, 0.0
    try:
        lang = _DETECTOR.detect_language_of(text)
        if lang is not None:
            conf = _DETECTOR.compute_language_confidence(text, lang)
            return lang, conf
    except Exception:
        pass
    return None, 0.0


def is_english_description(
    description: str,
    title: str,
    subjects: List[str],
    threshold: float,
) -> Tuple[bool, str]:
    """
    Detect if a work is English.

    Returns (is_english, reason) where reason is one of:
      'english_high_conf', 'english_low_conf', 'non_english', 'uncertain', 'no_text'
    """
    if not description or len(description.strip()) < 5:
        fallback = (title or "") + " " + " ".join(subjects or [])
        if not fallback.strip():
            return False, "no_text"
        lang, conf = detect_language_confidence(fallback)
        if lang == Language.ENGLISH and conf >= threshold:
            return True, "english_low_conf"
        if lang == Language.ENGLISH:
            return False, "uncertain"
        if lang is not None and conf >= threshold:
            return False, "non_english"
        return False, "uncertain"

    lang, conf = detect_language_confidence(description)

    if lang == Language.ENGLISH and conf >= threshold:
        return True, "english_high_conf"
    if lang == Language.ENGLISH and conf < threshold:
        fallback = (title or "") + " " + " ".join(subjects or [])
        if fallback.strip():
            lang2, conf2 = detect_language_confidence(fallback)
            if lang2 == Language.ENGLISH and conf2 >= conf:
                return True, "english_low_conf"
        return False, "uncertain"

    if lang is not None and lang != Language.ENGLISH and conf >= threshold:
        return False, "non_english"

    return False, "uncertain"


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------
def normalize_title_author(title: str, author: str) -> str:
    combined = (title + "||" + author).lower()
    combined = re.sub(r"[^a-z0-9]+", "", combined)
    return combined


def assign_genre(subjects: List[str]) -> str:
    subjects_lower = [s.lower() for s in subjects]
    for keyword, genre in config.SUBJECT_TO_GENRE:
        kw_lower = keyword.lower()
        for s in subjects_lower:
            if kw_lower in s:
                return genre
    return "Other"
# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 1: fetch books from Open Library dumps")
    parser.add_argument("--limit", type=int, default=config.STAGE_LIMIT,
                        help="Target number of books (top by popularity) for Stage A")
    parser.add_argument("--candidate-limit", type=int, default=DEFAULT_CANDIDATE_LIMIT,
                        help="Top-N candidates by popularity before joining")
    parser.add_argument("--min-popularity", type=int, default=0,
                        help="Minimum ratings count to consider a work")
    parser.add_argument("--lang-threshold", type=float, default=DEFAULT_LANG_CONFIDENCE_THRESHOLD,
                        help="Lingua confidence threshold for English detection (0-1)")
    parser.add_argument("--use-editions", action="store_true",
                        help="Also download/parse editions dump for English-edition filter (Stage C)")
    parser.add_argument("--exclude-non-english", action="store_true",
                        help="Exclude books detected as non-English by lingua")
    args = parser.parse_args()

    warn_if_low_disk(gb_warning=20.0)

    ua = config.OL_USER_AGENT
    print(f"User-Agent: {ua}")
    print(f"Stage limit: {args.limit:,} books")
    print(f"Candidate limit: {args.candidate_limit:,} (top by popularity)")
    print(f"Min popularity: {args.min_popularity}")
    print(f"Language threshold: {args.lang_threshold}")
    print(f"Exclude non-English: {args.exclude_non_english}")
    print(f"Use editions dump: {args.use_editions}")
    print()

    # ------------------------------------------------------------------
    # Step 1: Download dumps (works, authors, ratings; skip editions unless --use-editions)
    # ------------------------------------------------------------------
    print("=" * 60)
    print("STEP 1: Download Open Library dumps")
    print("=" * 60)
    raw_paths = download_all_dumps(ua, skip_editions=not args.use_editions)
    print()
    # ------------------------------------------------------------------
    # Step 2: Parse ratings -> popularity per work key
    # ------------------------------------------------------------------
    print("=" * 60)
    print("STEP 2: Parse ratings -> popularity per work")
    print("=" * 60)
    rating_counts = parse_ratings(raw_paths["ratings"])

    ranked = sorted(rating_counts.items(), key=lambda x: x[1], reverse=True)
    candidate_keys = set(wk for wk, _ in ranked[:args.candidate_limit])
    print(f"  Selected {len(candidate_keys):,} top candidates by popularity")
    if ranked:
        min_pop_candidate = ranked[args.candidate_limit - 1][1] if len(ranked) >= args.candidate_limit else ranked[-1][1]
        print(f"  Minimum popularity among candidates: {min_pop_candidate}")
    print()

    # ------------------------------------------------------------------
    # Step 3: Stream works dump, retain only candidates
    # ------------------------------------------------------------------
    print("=" * 60)
    print("STEP 3: Stream works dump, retain candidates only")
    print("=" * 60)
    works_path = config.RAW_DIR / "candidate_works.jsonl"
    n_works = stream_works_candidates(raw_paths["works"], candidate_keys, works_path)
    print()

    # ------------------------------------------------------------------
    # Step 4: Stream authors -> author map
    # ------------------------------------------------------------------
    print("=" * 60)
    print("STEP 4: Stream authors -> key->name map")
    print("=" * 60)
    authors_path = config.RAW_DIR / "author_map.json"
    n_authors = stream_authors(raw_paths["authors"], authors_path)

    with open(authors_path, "r", encoding="utf-8") as f:
        author_map = json.load(f)
    print()
    # ------------------------------------------------------------------
    # Step 5: Join, filter, deduplicate, assign genre, language detection
    # ------------------------------------------------------------------
    print("=" * 60)
    print("STEP 5: Join, filter, deduplicate, assign genre, language detection")
    print("=" * 60)

    dropped = {
        "no_text": 0,
        "duplicate_work_key": 0,
        "duplicate_title_author": 0,
        "non_english_description": 0,
        "uncertain_language": 0,
        "below_min_popularity": 0,
    }

    seen_work_keys: Set[str] = set()
    seen_title_author: Set[str] = set()
    kept_records: List[dict] = []

    lang_reason_counts: Dict[str, int] = {}

    t0 = time.time()
    with open(works_path, "r", encoding="utf-8") as f:
        pbar = tqdm(unit=" records", desc="joining", leave=False)
        for line in f:
            pbar.update(1)
            rec = json.loads(line)

            wk = rec["work_key"]
            if wk in seen_work_keys:
                dropped["duplicate_work_key"] += 1
                continue

            title = rec["title"]
            author_keys = rec["author_keys"]
            author_names = [author_map.get(ak, "Unknown") for ak in author_keys]
            author = "; ".join(author_names) if author_names else "Unknown"
            year = rec["first_publish_year"]
            subjects = rec["subjects"]
            description = rec["description"]
            cover_id = rec["cover_id"]

            pop = rating_counts.get(wk, 0)
            if pop < args.min_popularity:
                dropped["below_min_popularity"] += 1
                continue

            has_desc = bool(description and len(description) >= MIN_DESCRIPTION_LEN)
            has_subjects = len(subjects) >= MIN_SUBJECTS
            if not has_desc and not has_subjects:
                dropped["no_text"] += 1
                continue

            norm = normalize_title_author(title, author)
            if norm in seen_title_author:
                dropped["duplicate_title_author"] += 1
                continue

            is_eng, lang_reason = is_english_description(description, title, subjects, args.lang_threshold)
            lang_reason_counts[lang_reason] = lang_reason_counts.get(lang_reason, 0) + 1

            if not is_eng:
                if lang_reason == "non_english":
                    dropped["non_english_description"] += 1
                elif lang_reason == "uncertain":
                    dropped["uncertain_language"] += 1
                continue

            genre = assign_genre(subjects)

            kept_records.append({
                "work_key": wk,
                "title": title,
                "author": author,
                "year": year,
                "genre": genre,
                "subjects": subjects,
                "description": description,
                "cover_id": cover_id,
                "popularity": pop,
            })

            seen_work_keys.add(wk)
            seen_title_author.add(norm)

        pbar.close()

    dt = time.time() - t0
    print(f"  [done] {len(kept_records):,} records kept ({dt:.1f}s)")
    print(f"  Dropped - no text: {dropped['no_text']:,}, dup work key: {dropped['duplicate_work_key']:,}, "
          f"dup title+author: {dropped['duplicate_title_author']:,}, "
          f"non-English desc: {dropped['non_english_description']:,}, "
          f"uncertain language: {dropped['uncertain_language']:,}, "
          f"below min popularity: {dropped['below_min_popularity']:,}")
    print()
    print("  Language detection reasons:")
    for reason, count in sorted(lang_reason_counts.items()):
        print(f"    {reason}: {count:,}")
    print()
    # ------------------------------------------------------------------
    # Step 6: Take TOP N by popularity for Stage A
    # ------------------------------------------------------------------
    print("=" * 60)
    print(f"STEP 6: Take TOP {args.limit} by popularity (Stage A)")
    print("=" * 60)

    kept_records.sort(key=lambda r: r["popularity"], reverse=True)
    stage_a = kept_records[:args.limit]
    print(f"  Selected {len(stage_a):,} books (top by popularity)")
    if len(kept_records) > args.limit:
        min_pop_in_stage = stage_a[-1]["popularity"]
        print(f"  Minimum popularity in Stage A: {min_pop_in_stage}")
    print()

    # ------------------------------------------------------------------
    # Step 7: Write Parquet in chunks
    # ------------------------------------------------------------------
    print("=" * 60)
    print("STEP 7: Write Parquet chunks")
    print("=" * 60)

    import pandas as pd
    import pyarrow as pa
    import pyarrow.parquet as pq

    config.PARQUET_DIR.mkdir(parents=True, exist_ok=True)

    for old in config.PARQUET_DIR.glob("books_*.parquet"):
        old.unlink()

    schema = pa.schema([
        ("work_key", pa.string()),
        ("title", pa.string()),
        ("author", pa.string()),
        ("year", pa.int32()),
        ("genre", pa.string()),
        ("subjects", pa.list_(pa.string())),
        ("description", pa.string()),
        ("cover_id", pa.int32()),
        ("popularity", pa.int64()),
    ])

    chunk_idx = 0
    for i in range(0, len(stage_a), PARQUET_CHUNK_ROWS):
        chunk = stage_a[i:i + PARQUET_CHUNK_ROWS]
        df = pd.DataFrame(chunk)
        df["year"] = df["year"].astype("Int32")
        df["cover_id"] = df["cover_id"].astype("Int32")
        df["popularity"] = df["popularity"].astype("Int64")

        table = pa.Table.from_pandas(df, schema=schema, preserve_index=False)
        out_file = config.PARQUET_DIR / f"books_{chunk_idx:03d}.parquet"
        pq.write_table(table, out_file)
        chunk_idx += 1

    print(f"  Wrote {chunk_idx} Parquet file(s) to {config.PARQUET_DIR}")
    print()

    # ------------------------------------------------------------------
    # Step 8: Report
    # ------------------------------------------------------------------
    print("=" * 60)
    print("STAGE A REPORT")
    print("=" * 60)
    print(f"Candidate works extracted: {n_works:,}")
    print(f"Records after filtering/dedup: {len(kept_records):,}")
    print(f"Stage A selected: {len(stage_a):,}")
    print()
    print("Dropped counts:")
    for k, v in dropped.items():
        print(f"  {k}: {v:,}")
    print()
    print("Language detection reasons:")
    for reason, count in sorted(lang_reason_counts.items()):
        print(f"  {reason}: {count:,}")
    print()

    non_english_found = dropped["non_english_description"] + dropped["uncertain_language"]
    print(f"  Non-English / uncertain descriptions found: {non_english_found:,}")
    print()

    from collections import Counter
    genre_counts = Counter(r["genre"] for r in stage_a)
    total = len(stage_a)
    print("Genre distribution (Stage A):")
    if total == 0:
        print("  (no books selected — check language detection threshold)")
    else:
        for g in config.GENRES:
            c = genre_counts.get(g, 0)
            print(f"  {g}: {c:,} ({100.0 * c / total:.1f}%)")
        other_share = 100.0 * genre_counts.get("Other", 0) / total
        print(f"  'Other' share: {other_share:.1f}%")
    print()

    import random
    random.seed(42)
    if stage_a:
        sample = random.sample(stage_a, min(20, len(stage_a)))
        print("20 random rows:")
        for r in sample:
            print(f"  {r['work_key']} | {r['title'][:50]} | {r['author'][:40]} | "
                  f"{r['year']} | {r['genre']} | pop={r['popularity']} | "
                  f"subjects={r['subjects'][:3]}")
    else:
        print("20 random rows: (none selected)")
    print()

    print("Stage A complete. Parquet files in:", config.PARQUET_DIR)


if __name__ == "__main__":
    main()