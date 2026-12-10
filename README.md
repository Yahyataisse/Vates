<p align="center">
  <img src="assets/banner.svg" alt="Vates Banner — Vox Localis, Ratio Libera" width="100%" />
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-E0B84C.svg" alt="License: MIT" /></a>
  <img src="https://img.shields.io/badge/Python-3.10%2B-8A3FA0.svg" alt="Python 3.10+" />
  <a href=".github/workflows/ci.yml"><img src="https://img.shields.io/badge/CI-Ruff%20%7C%20Pytest%20%7C%20Vite-2ea44f.svg" alt="CI" /></a>
  <img src="https://img.shields.io/badge/PRs-welcome-6B2D7B.svg" alt="PRs Welcome" />
  <img src="https://img.shields.io/badge/Privacy-100%25%20Local%20%C2%B7%20Zero%20Telemetry-10b981.svg" alt="Privacy: 100% Local" />
</p>

<h3 align="center">
  <em>Vox Localis, Ratio Libera</em> — Local-first Roman-inspired AI chat &amp; Hugging Face runtime for open-source LLMs.
</h3>
<p align="center">
  <img src="assets/screenshots.jpeg" alt="Vates Banner — Vox Localis, Ratio Libera" width="100%" />
</p>
---

## Why Vates?

In classical Rome, a ***vātēs*** was an inspired sage and keeper of counsel. **Vates** brings that spirit to modern open-source AI:

- **Zero cloud lock-in, zero telemetry**: Every prompt, document, embedding, and token generated stays strictly on your hardware.
- **Hardware-aware from second zero**: Automatically detects your CPU, RAM, GPU/VRAM (NVIDIA CUDA, AMD ROCm, Apple Metal, or CPU-only), and disk space, classifying every model as ✅ *Runs great*, ⚠️ *Runs slowly*, or ❌ *Too large*.
- **One core, two interfaces**: Switch seamlessly between a **Roman-inspired Web UI** (`localhost:8420`) and a **Rich Terminal TUI** (`vates chat`), backed by an **OpenAI-compatible API** (`/v1/chat/completions`, `/v1/models`).
- **Any Hugging Face model**: Browse the curated verified catalog or paste any repo ID (e.g., `Qwen/Qwen3-8B`) to inspect quantizations and install locally.

---

## Features

- 🖥️ **Hardware Detection**: Cross-platform CPU, RAM, NVIDIA CUDA, AMD ROCm/DRM, Apple Silicon Metal, and disk-space profiling.
- 📚 **Curated Compatibility Catalog**: Pre-verified GGUF models across **Qwen 3 / 2.5**, **Llama 3.1 / 3.2**, **Gemma 2 / 3**, **Mistral**, **Phi-3.5 / Phi-4**, and **DeepSeek-R1-Distill** with task, size, license, and compatibility filters.
- 🤗 **Live Hugging Face Integration**: Live Hub search, manual repo inspection (`Qwen/Qwen3-8B` automatically discovers matching GGUF quantizations), and local chmod-`0600` HF token support for gated models.
- ⬇️ **Resumable Download Manager**: Chunked HTTP Range resume, live speed & ETA via SSE, pause/resume/cancel, SHA-256 verification, pre-flight disk checks, and local `.gguf` import.
- ⚡ **Pluggable Inference Backends**: Primary `llama.cpp` (`llama-cpp-python`) engine with automatic GPU offload, plus clean adapters for **Ollama** and **Transformers**.
- 💬 **Full-Featured Chat Workspace**:
  - Streaming token-by-token responses with live tok/s, RAM RSS, and context usage
  - Markdown, syntax-highlighted code blocks with copy button, and KaTeX LaTeX math
  - Multi-conversation sidebar with search, pin, rename, delete, branch, and Markdown/JSON export
  - Edit & regenerate messages, system persona presets (*Roman Scholar*, *Systems Coder*, *Polyglot Translator*, *Socratic Tutor*), and sampling parameters drawer
- 📜 **Athenaeum (RAG, Memory, Prompts & Plugins)**:
  - Chat with local **PDF, DOCX, MD, TXT** files with inline source citations
  - Reusable prompt library with JSON import/export & local user-controlled memory facts
  - Sandboxed local tools (`calculator`, `code_runner`, scoped `file_reader`, opt-in `web_search`)
- ⚖️ **Side-by-Side Model Compare & Local Benchmarks**: Compare two installed models on the same prompt and save TTFT & tok/s benchmark runs.
- 🌍 **Roman Aesthetic, Dark/Light Themes & i18n**: *Obsidian Forum* (Dark) and *Roman Marble* (Light) themes, full **English & Arabic (RTL)** UI, `Ctrl/Cmd+K` command palette, Voice I/O, Vision image input, and PWA support.
- 🩺 **Terminal Mode & Diagnostics**: `vates chat`, `vates models`, `vates install`, `vates search`, `vates doctor`, `vates benchmark`, `vates serve`.

### Screenshots

> *Placeholder: Capture Web UI (Obsidian Forum Dark / Roman Marble Light) and Terminal Chat (`vates chat`) screenshots in `docs/screenshots/`.*

---

## Hardware Requirements & Supported Platforms

| Tier | RAM | GPU / VRAM | Recommended Models |
| :--- | :--- | :--- | :--- |
| **Entry (CPU-only)** | 8 GB | None | `Qwen3-0.6B`, `Qwen2.5-0.5B`, `Llama-3.2-1B`, `Gemma-3-1B` (`Q4_K_M`) |
| **Mainstream Laptop** | 16 GB | Optional 4–6 GB | `Qwen3-4B`, `Phi-4-mini`, `Gemma-3-4B`, `Llama-3.2-3B` (`Q4_K_M`) |
| **Workstation / Apple Silicon** | 32 GB+ | 8–16 GB+ CUDA/ROCm/Metal | `Qwen3-8B`, `Llama-3.1-8B`, `Qwen2.5-Coder-7B`, `Mistral-7B` |

**Supported OS**: Linux (`x86_64`, `arm64`), macOS (Apple Silicon Metal & Intel), Windows 10/11.

---

## Installation

### 1. Using `pipx` or `pip` (Recommended)

```bash
pipx install "git+https://github.com/yahyataisse/vates.git#egg=vates[llamacpp]"
```

Or with `pip`:

```bash
pip install "git+https://github.com/yahyataisse/vates.git#egg=vates[llamacpp]"
```

### 2. From Source

```bash
git clone https://github.com/yahyataisse/vates.git
cd vates
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,llamacpp]"
cd web && npm install && npm run build && cd ..
```

### 3. Docker

```bash
docker compose up --build -d
# Open http://127.0.0.1:8420
```

### 4. One-Line Install Scripts

**Linux / macOS:**
```bash
curl -fsSL https://raw.githubusercontent.com/yahyataisse/vates/main/scripts/install.sh | bash
```

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/yahyataisse/vates/main/scripts/install.ps1 | iex
```

---

## Quick Start

### Web Mode

```bash
vates --open
# or explicitly:
vates serve --host 127.0.0.1 --port 8420 --open
```

On first launch, Vates profiles your hardware, highlights the best-fit model, and offers a one-click starter install.

### Terminal Mode

```bash
# Diagnose your system and GPU drivers
vates doctor

# Inspect hardware and recommended models
vates hardware
vates models

# Install a compact starter model
vates install unsloth/Qwen3-0.6B-GGUF --yes

# Start interactive streaming terminal chat
vates chat
```

Inside `vates chat`, use slash commands: `/model`, `/system`, `/params`, `/rag`, `/save`, `/load`, `/clear`, `/stats`, `/help`, `/exit`.

---

## Installing Models (Catalog & Manual Repo ID)

- **From the Catalog**: Open **Model Forge** in the Web UI (or run `vates models`) to filter by compatibility, task (`chat`, `coding`, `reasoning`, `vision`), size, and license.
- **By Manual Hugging Face Repo ID**:
  ```bash
  # Direct GGUF repository
  vates install Qwen/Qwen3-4B-GGUF

  # Base model repository (Vates automatically discovers GGUF conversions)
  vates install Qwen/Qwen3-8B
  ```
- **Import Existing Local GGUF**:
  ```bash
  vates import /path/to/model-Q4_K_M.gguf
  ```

---

## Configuration & Hugging Face Token

Copy `.env.example` or configure settings in `~/.vates/config.json` (or the Web UI **Forum & Settings** tab):

| Variable | Default | Description |
| :--- | :--- | :--- |
| `VATES_HOME` | `~/.vates` | Storage directory for models, SQLite DB, RAG docs, and config |
| `VATES_HOST` | `127.0.0.1` | Bind address (loopback by default for privacy) |
| `VATES_PORT` | `8420` | HTTP server port |
| `VATES_BACKEND` | `auto` | `auto`, `llamacpp`, `ollama`, or `transformers` |
| `VATES_CONTEXT_LENGTH` | `4096` | Default context window |
| `VATES_GPU_LAYERS` | `-1` | GPU offload layers (`-1` = auto) |
| `VATES_LANGUAGE` | `en` | UI language (`en` or `ar`) |
| `HF_TOKEN` | *unset* | Optional Hugging Face token for gated/private repos |

To store a Hugging Face token securely via the Web UI, paste it in **Settings → Hugging Face Token**; Vates writes it locally to `~/.vates/hf_token` with `0600` permissions and never logs it.

---

## OpenAI-Compatible Local API

Every model installed in Vates is automatically exposed via standard OpenAI endpoints at `http://127.0.0.1:8420/v1`:

### `curl`

```bash
curl http://127.0.0.1:8420/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "unsloth/Qwen3-0.6B-GGUF:Q4_K_M",
    "messages": [
      {"role": "system", "content": "You are a Roman scholar."},
      {"role": "user", "content": "Give me a concise Stoic maxim."}
    ],
    "temperature": 0.7,
    "stream": false
  }'
```

### Python (`openai` SDK)

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8420/v1", api_key="local-vates")

stream = client.chat.completions.create(
    model="unsloth/Qwen3-0.6B-GGUF:Q4_K_M",
    messages=[{"role": "user", "content": "Explain how GGUF quantization works."}],
    stream=True,
)
for chunk in stream:
    print(chunk.choices[0].delta.content or "", end="", flush=True)
```

---

## Architecture Overview

```mermaid
flowchart TB
    subgraph Interfaces
        WEB["React + TypeScript Roman Web UI (PWA)"]
        CLI["Typer + Rich Terminal TUI (vates chat)"]
        OAI["External Tools (OpenAI SDK / curl)"]
    end

    subgraph API["FastAPI Server (127.0.0.1:8420)"]
        REST["REST & SSE Endpoints (/api/*)"]
        V1["OpenAI-Compatible Routes (/v1/*)"]
    end

    subgraph Core["Vates Core Engine"]
        HW["Hardware Profiler (CPU / RAM / CUDA / ROCm / Metal)"]
        CAT["Catalog & Compatibility Estimator"]
        HF["Hugging Face Hub Inspector & Resumable Downloader"]
        RAG["Local RAG & Sandboxed Plugins"]
        DB["SQLite Storage (WAL)"]
        REG["Pluggable Backend Registry"]
    end

    subgraph Backends["Local Inference Backends"]
        LCPP["llama.cpp (llama-cpp-python)"]
        OLL["Ollama Adapter"]
        TRF["Transformers Adapter"]
    end

    WEB --> REST
    CLI --> Core
    OAI --> V1
    REST --> Core
    V1 --> REG
    REG --> LCPP
    REG --> OLL
    REG --> TRF
```

---

## Roadmap

- [ ] Native Apple Silicon `mlx-lm` backend adapter
- [ ] Optional `vLLM` high-throughput serving backend
- [ ] Local Whisper.cpp & Piper binary auto-provisioning for offline native voice
- [ ] Multi-node split-GGUF download support in the catalog UI

---

## Contributing & Documentation

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), and the developer guides in `docs/`:
- [Adding an Inference Backend](docs/backends.md)
- [Adding Catalog Models](docs/catalog.md)
- [Developing Plugins](docs/plugins.md)

---

## Troubleshooting / FAQ

- **Model fails to load / Out of Memory**: Pick a smaller quantization (`Q4_K_M` or `Q3_K_M`) or lower `context_length` in Parameters / Settings.
- **Gated repository (`401` / `403`)**: Accept the model license on huggingface.co and save your HF token in **Settings**.
- **GPU not used**: Run `vates doctor` to check whether `llama-cpp-python` was compiled with CUDA/ROCm/Metal support for your driver.

---

## Acknowledgments

- [llama.cpp](https://github.com/ggerganov/llama.cpp) & [llama-cpp-python](https://github.com/abetlen/llama-cpp-python)
- [Hugging Face Hub](https://huggingface.co)
- [FastAPI](https://fastapi.tiangolo.com/), [Typer](https://typer.tiangolo.com/), [Rich](https://rich.readthedocs.io/), [React](https://react.dev/), and [Tailwind CSS](https://tailwindcss.com/)

---

## License & Author

Released under the **[MIT License](LICENSE)**.

Created by **Yahya Taisse** · *Vox Localis, Ratio Libera*.
# Vates
# Vates
