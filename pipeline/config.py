"""Configuration for Book Vector Map pipeline.

Central place for subjects, genre keyword rules, paths, and Open Library settings.
"""

from pathlib import Path
import os

# ---------------------------------------------------------------------------
# Project paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PARQUET_DIR = DATA_DIR / "parquet"
EMBEDDINGS_DIR = DATA_DIR / "embeddings"
WEB_DIR = DATA_DIR / "web"

PIPELINE_DIR = Path(__file__).resolve().parent

# ---------------------------------------------------------------------------
# Open Library dump settings
# ---------------------------------------------------------------------------
# Full dated dumps from archive.org (ol_exports collection).
# The openlibrary.org/data/ "latest" files are small samples, not full dumps.
# Most recent: ol_dump_2025-11-06
OL_DUMP_DATE = "2025-11-06"
OL_DUMP_BASE = "https://archive.org/download/ol_dump_{date}".format(date=OL_DUMP_DATE)

OL_DUMP_FILES = {
    "works": "ol_dump_works_{date}.txt.gz".format(date=OL_DUMP_DATE),
    "editions": "ol_dump_editions_{date}.txt.gz".format(date=OL_DUMP_DATE),
    "authors": "ol_dump_authors_{date}.txt.gz".format(date=OL_DUMP_DATE),
    "ratings": "ol_dump_ratings_{date}.txt.gz".format(date=OL_DUMP_DATE),
    "reading_log": "ol_dump_reading-log_{date}.txt.gz".format(date=OL_DUMP_DATE),
}

# User-Agent required by Open Library. Set OL_USER_AGENT in .env.
OL_USER_AGENT = os.getenv("OL_USER_AGENT", "BookVectorMap/1.0 (contact: you@example.com)")

# ---------------------------------------------------------------------------
# Subjects used for discovery and genre assignment
# ---------------------------------------------------------------------------
SUBJECTS = [
    "fantasy", "science fiction", "mystery", "thriller", "romance",
    "historical fiction", "literary fiction", "horror", "classics",
    "science", "philosophy", "self-help", "biography",
]

# Fixed genre list (~10 genres + "Other" fallback)
GENRES = [
    "Fantasy",
    "Sci-Fi",
    "Mystery & Thriller",
    "Romance",
    "Historical Fiction",
    "Literary Fiction",
    "Horror",
    "Classics",
    "Science & Ideas",
    "Self-Help",
    "Other",
]

# Subject keyword -> genre mapping (first match wins)
SUBJECT_TO_GENRE = [
    ("fantasy", "Fantasy"),
    ("science fiction", "Sci-Fi"),
    ("sci-fi", "Sci-Fi"),
    ("mystery", "Mystery & Thriller"),
    ("thriller", "Mystery & Thriller"),
    ("detective", "Mystery & Thriller"),
    ("crime", "Mystery & Thriller"),
    ("romance", "Romance"),
    ("historical fiction", "Historical Fiction"),
    ("history", "Historical Fiction"),
    ("literary fiction", "Literary Fiction"),
    ("horror", "Horror"),
    ("gothic", "Horror"),
    ("classics", "Classics"),
    ("classic", "Classics"),
    ("science", "Science & Ideas"),
    ("philosophy", "Science & Ideas"),
    ("self-help", "Self-Help"),
    ("self help", "Self-Help"),
    ("biography", "Other"),  # biographies don't fit neatly; land in Other unless another rule matches
    ("memoir", "Other"),
]

# ---------------------------------------------------------------------------
# Text / quality filters
# ---------------------------------------------------------------------------
MIN_DESCRIPTION_LEN = 80          # description must be >= this many chars
MIN_SUBJECTS = 3                  # or have >= this many subjects
MAX_DESCRIPTION_EMBED_CHARS = 1200  # truncate description for embedding text

# ---------------------------------------------------------------------------
# Stage limits
# ---------------------------------------------------------------------------
STAGE_LIMIT = int(os.getenv("STAGE_LIMIT", "50000"))   # Stage A target
STAGE_B_LIMIT = 500_000                                 # Stage B target

# ---------------------------------------------------------------------------
# Embedding settings
# ---------------------------------------------------------------------------
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
EMBEDDING_DEVICE = os.getenv("DEVICE", "cpu")   # "cuda" or "cpu"
EMBEDDING_NORMALISE = True
EMBEDDING_DTYPE = "float16"

# ---------------------------------------------------------------------------
# UMAP / HDBSCAN settings
# ---------------------------------------------------------------------------
UMAP_N_NEIGHBORS = 15
UMAP_MIN_DIST = 0.1
UMAP_RANDOM_STATE = 42
UMAP_METRIC = "cosine"

UMAP_2D_SAMPLE = 200_000      # fit 2D UMAP on this many random books
UMAP_10D_SAMPLE = 200_000     # fit 10D UMAP for clustering on this many

HDBSCAN_MIN_CLUSTER_SIZE = 50
HDBSCAN_MIN_SAMPLES = 10

COARSE_CLUSTERS = 30
FINE_CLUSTERS = 400

# ---------------------------------------------------------------------------
# Nearest neighbours
# ---------------------------------------------------------------------------
N_NEIGHBOURS = 8

# ---------------------------------------------------------------------------
# Web export
# ---------------------------------------------------------------------------
SHARD_SIZE = 5000   # books per detail shard