# Third-Party Notices

This project uses the following third-party software and data:

## Software

| Package | License | Source |
|---------|---------|--------|
| transformers | Apache 2.0 License (VERIFIED via importlib.metadata) | https://github.com/huggingface/transformers |
| sentence-transformers | UNVERIFIED (MIT expected) | https://github.com/UKPLab/sentence-transformers |
| playwright | UNVERIFIED (MIT expected) | https://github.com/microsoft/playwright |
| numpy | UNVERIFIED (BSD expected) | https://github.com/numpy/numpy |
| scikit-learn | UNVERIFIED (BSD expected) | https://github.com/scikit-learn/scikit-learn |
| faiss-cpu | UNVERIFIED (MIT expected) | https://github.com/facebookresearch/faiss |

License names marked UNVERIFIED could not be confirmed from installed package metadata via `importlib.metadata`.

## Data

- **Open Library data**: book titles, authors, subjects, and cover IDs from Open Library. Subject to Open Library's terms of use: https://openlibrary.org/developers/terms
- **BAAI/bge-small-en-v1.5**: sentence embedding model used to compute book vectors. Model card: https://huggingface.co/BAAI/bge-small-en-v1.5
- **Xenova ONNX weights**: browser-compatible model weights via transformers.js: https://huggingface.co/Xenova/bge-small-en-v1.5

## UMAP / clustering

- UMAP projection and KMeans clustering: UNVERIFIED license (scikit-learn expected BSD)
