# Adding Models to the Curated Catalog

All curated models live in `CURATED_CATALOG` inside `vates/core/catalog.py`.

## Verification Rules

Before adding any `CatalogModel` entry, verify the repository on the official Hugging Face Hub API:

```bash
curl -s "https://huggingface.co/api/models/<repo_id>?blobs=true" | python3 -m json.tool
```

Confirm:
1. Exact `repo_id` (e.g. `Qwen/Qwen3-8B-GGUF`).
2. Exact `filename` (single-file GGUF recommended, e.g. `Qwen3-8B-Q4_K_M.gguf`).
3. Exact `size_bytes` from `siblings[].size`.
4. Accurate `license`, `params_b`, `context_length`, and `tasks` (`chat`, `coding`, `reasoning`, `vision`).
5. Run `pytest tests/test_hardware_and_catalog.py` to verify catalog consistency.
