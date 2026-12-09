import json
import numpy as np
import pandas as pd
import random
from pathlib import Path

WEB_DIR = Path("D:/BooksVM/data/web")

CLASSICS_SUBJECTS_EXACT = {"classic literature","classics"}

# Load genre_id.bin
genre_ids = np.fromfile(WEB_DIR / "meta" / "genre_id.bin", dtype=np.uint8)

# Build reverse index: row -> work_key
with open(WEB_DIR / "index.json", encoding="utf-8") as f:
    index = json.load(f)
row_to_wk = {row: wk for wk, row in index.items()}

# Load shards to get titles, authors, subjects
shard_cache = {}
def get_book_info(row):
    shard_num = row // 1000
    shard_pos = row % 1000
    shard_path = WEB_DIR / "shards" / f"shard_{shard_num:03d}.json"
    if shard_num not in shard_cache:
        with open(shard_path, encoding="utf-8") as f:
            shard_cache[shard_num] = json.load(f)
    shard_data = shard_cache[shard_num]
    entry = shard_data[shard_pos]
    return entry.get('title', '?'), entry.get('author', '?'), entry.get('subjects', [])

# Find all Classics books (genre_id=2)
classics_rows = [i for i, g in enumerate(genre_ids) if g == 2]
print(f"Total Classics books: {len(classics_rows)}")

# Check each classic has exact subject match
no_match = []
for row in classics_rows:
    wk = row_to_wk.get(row)
    title, author, subjects = get_book_info(row)
    sl = [s.lower().strip() for s in subjects]
    matched = [s for s in sl if s in CLASSICS_SUBJECTS_EXACT]
    if not matched:
        no_match.append((title, author, wk, subjects))

print(f"Classics with NO exact subject match: {len(no_match)}")
for title, author, wk, subjects in no_match[:20]:
    print(f"  {title} by {author} ({wk}) subjects={subjects}")

# Print 30 random Classics with matched subject
random.seed(42)
sample_rows = random.sample(classics_rows, min(30, len(classics_rows)))
print(f"\n30 Random Classics with matched subject:")
for row in sorted(sample_rows):
    wk = row_to_wk.get(row)
    title, author, subjects = get_book_info(row)
    sl = [s.lower().strip() for s in subjects]
    matched = [s for s in sl if s in CLASSICS_SUBJECTS_EXACT]
    print(f"  {title} by {author} | matched: {matched}")