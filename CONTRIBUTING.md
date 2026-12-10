# Contributing to Vates

Contributions to **Vates** are warmly welcomed!

## Development Setup

```bash
git clone https://github.com/yahyataisse/vates.git
cd vates
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,llamacpp]"
cd web && npm install && npm run build && cd ..
```

## Checks Before Opening a PR

1. Run Python linter & tests:
   ```bash
   ruff check vates tests
   pytest -v
   ```
2. Run Web UI linter & build:
   ```bash
   cd web && npm run lint && npm run build
   ```
3. Keep all inference 100% local-first with zero telemetry.
4. For catalog additions, verify the Hugging Face repository ID, license, and exact GGUF filename/byte size against `https://huggingface.co/api/models/<repo-id>`.
