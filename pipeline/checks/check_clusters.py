import json, numpy as np
from pathlib import Path

WEB = Path("D:/BooksVM/data/web")
with open(WEB / "cluster_labels.json", encoding="utf-8") as f:
    li = json.load(f)

print("Coarse cluster labels:")
for k in sorted(li['coarse_labels'].keys(), key=int):
    print(f"  {k}: {li['coarse_labels'][k]}")

print()
print("Fine cluster labels (first 25):")
for k in sorted(li['fine_labels'].keys(), key=int)[:25]:
    print(f"  {k}: {li['fine_labels'][k]}")