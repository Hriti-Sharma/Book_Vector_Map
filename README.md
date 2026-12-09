# Book Vector Map

A map of 48,981 popular English books mapped by semantic similarity. Each dot is a book; distance on the map reflects semantic similarity. Colors show genre. Built with Open Library data, BAAI/bge-small-en-v1.5 embeddings, UMAP projection, and KMeans clustering.

## Run locally

From `D:\BooksVM`, serve the web directory:

```
python -m http.server 8000
```

Then open `http://localhost:8000/web/` in your browser.

## Rebuild the data

The data pipeline runs in this order:

1. **Fetch** – download Open Library metadata and covers
2. **Embed** – compute BAAI/bge-small-en-v1.5 sentence embeddings
3. **Projection and clustering** – UMAP to 2D, then KMeans (200 fine + 22 coarse clusters)
4. **Genre assignment** – assign Open Library subjects to genre buckets
5. **Export** – write coords.f32, embeddings_q8.bin, shards, index.json, etc.
6. **Build** – `python pipeline/build_site.py --out docs`

## Build docs

```
python pipeline/build_site.py --out docs
```

This copies `web/` and `data/web/` into `docs/`, rewrites cache-busting hashes, and outputs a deployable static site.

## Deploy

- **GitHub Pages**: push to the `main` branch, enable Pages from the `/docs` folder
- **Cloudflare Pages**: connect the repo, set output directory to `docs`, no build command

## Repository contents

- `web/` – the single-page application (index.html + embedded CSS/JS)
- `pipeline/` – data pipeline and test checks
- `docs/` – built static site (GitHub Pages / Cloudflare Pages output)
- `data/web/` – runtime data served to the browser (coords, embeddings, shards, labels)
