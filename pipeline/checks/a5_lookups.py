"""A5: Lookups for specific books and prefix search."""
import json
import os
import sys
from pathlib import Path

# Add repository root so this script can import pipeline.config when run directly.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.config import WEB_DIR, SHARD_SIZE

WEB = Path(os.getenv("LOOKUPS_DATA_DIR", str(WEB_DIR)))

# Load index
with open(WEB / "index.json", encoding="utf-8") as f:
    index = json.load(f)

# Load shards
shard_cache = {}
def get_entry(wk):
    row = index.get(wk)
    if row is None: return None, None
    sn = row // SHARD_SIZE; sp = row % SHARD_SIZE
    if sn not in shard_cache:
        with open(WEB / "shards" / f"shard_{sn:03d}.json", encoding="utf-8") as f:
            shard_cache[sn] = json.load(f)
    return row, shard_cache[sn][sp]

targets = {
    "Animal Farm": "/works/OL1168007W",
    "The Hunger Games": "/works/OL5735363W",
    "Gone Girl": "/works/OL16239762W",
    "Atomic Habits": None,
    "Dune": "/works/OL893415W",
}

# Find Atomic Habits
for wk, row in index.items():
    sn = row // SHARD_SIZE; sp = row % SHARD_SIZE
    if sn not in shard_cache:
        with open(WEB / "shards" / f"shard_{sn:03d}.json", encoding="utf-8") as f:
            shard_cache[sn] = json.load(f)
    e = shard_cache[sn][sp]
    if "atomic habits" in e['title'].lower():
        targets["Atomic Habits"] = wk
        break

print("=== Book lookups from shards ===")
for name, wk in targets.items():
    row, e = get_entry(wk)
    if e:
        print(f"  {name}: work_id={wk}, title={e['title']}, author={e['author']}, row={row}, genre={e['genre']}")
    else:
        print(f"  {name}: NOT FOUND (work_id={wk})")

print()
print("=== Prefix search index ===")
search_dir = WEB / "search"
for prefix in ["an", "hu", "go", "at", "du"]:
    pfx_path = search_dir / f"{prefix}.json"
    if pfx_path.exists():
        with open(pfx_path, encoding="utf-8") as f:
            entries = json.load(f)
        print(f"\nPrefix '{prefix}' ({len(entries)} results):")
        for e in entries[:10]:
            print(f"  {e['title']} by {e['author']} ({e['id']})")
    else:
        print(f"\nPrefix '{prefix}': not found")