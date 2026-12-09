content = '''"""Fix Gate 2: Export for web with proper alignment."""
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

CLASSICS_SUBJECTS_EXACT = {"classic literature","classic","classics","canon","literary canon"}
CLASSIC_AUTHORS = {"austen","dickens","tolstoy","dostoevsky","hemingway","fitzgerald","shakespeare","melville","homer","virgil","dante","chaucer","twain","bront","bronte","eliot","woolf","joyce","kafka","camus","orwell","huxley","wells","shelley","stoker","wilde","poe","hawthorne","wharton","cather","frost","dickinson","whitman","thoreau"}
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
    for sep in [":", "\\u2014", "\\u2013", " - "]:
        t = t.split(sep)[0]
    t = re.sub(r"\s+(book|volume|vol\\.?|part)\\s*\\d+.*$", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\\s+#\\d+.*$", "", t)
    for ew in ["abridged","illustrated","annotated","large print","movie tie-in","a novel","adaptation","edition"]:
        t = re.sub(r"\\s+" + re.escape(ew) + r"\\s*$", "", t, flags=re.IGNORECASE)
    t = re.sub(r"^(the|a|an)\\s+", "", t)
    t = re.sub(r"[^a-z0-9\\s]", "", t)
    t = re.sub(r"\\s+", " ", t).strip()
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