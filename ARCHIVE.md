# Archive

## What is committed

- `web/` – the single-page application
- `pipeline/` – data pipeline, test checks, build scripts
- `docs/` – built static site (output of `pipeline/build_site.py`)
- `data/web/` – runtime data served to the browser (coords, embeddings, shards, labels)
- `data/models/MANIFEST.json` – model manifest
- `README.md`, `ARCHIVE.md`, `LICENSE`, `THIRD_PARTY_NOTICES.md`

## What must be regenerated or re-downloaded

On a new machine, after cloning:

1. Install Python dependencies: `pip install -r requirements.txt`
2. Serve the site: `python -m http.server 8000` from `D:\BooksVM`
3. Open `http://localhost:8000/web/`

The `data/web/` directory is committed to the repository, so no data regeneration is needed to run the site. To regenerate the data from scratch, run the pipeline scripts in `pipeline/` in order: fetch, embed, projection/clustering, genre assignment, export, then `build_site.py`.

## Restoring on a new machine

```
git clone <repo-url> D:\BooksVM
cd D:\BooksVM
pip install -r requirements.txt
python -m http.server 8000
# Open http://localhost:8000/web/
```
