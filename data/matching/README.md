# Matching data (SYNTHETIC)

- `products.json`: hand-written ground truth over the invented fixture catalogs: which listings are the same product, plus a family and a train/test split for each product.
- `pairs.jsonl`: generated from `products.json` by `python -m bestcart.matching.pairs`. Do not edit by hand; a test fails if the file is stale.

Everything here is synthetic. Product and brand names are real-world names used only for realism; prices, stock and stores are invented. Because the catalogs are small and written by the author, metrics on this data measure the matching pipeline, not real-world accuracy.
