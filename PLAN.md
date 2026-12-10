# Vates — Architectural & Implementation Plan

> *Vox Localis, Ratio Libera* — Local Voice, Free Reason.

## 1. Naming & Identity

- **Project Name**: **Vates** (`vates` in CLI and Python package)
- **Historical Origin**: In classical Rome, a *vātēs* (plural *vātēs*) was an inspired sage, prophet, and keeper of counsel (Virgil, Horace, Livy). Unlike overused AI names (*Minerva*, *Oraculum*, *Sibylla*), **Vates** is short (5 letters, ergonomic CLI), authentically Roman, and unique in the local LLM ecosystem.
- **Visual Identity**:
  - **Palette**:
    - *Light Theme ("Roman Marble")*: Marble White `#F7F4EC`, Travertine Surface `#EFEAE0`, Deep Ink `#1B1922`, Imperial Tyrian Purple `#6B2D7B`, Laurel Gold `#B3881E`
    - *Dark Theme ("Obsidian Forum")*: Charcoal Obsidian `#111015`, Basalt Card `#1A1822`, Parchment Text `#F3EFE6`, Imperial Purple `#9D5BB2`, Laurel Gold `#E0B84C`
  - **Typography**: `Cinzel` (Roman inscribed serif headings), `Inter` (UI body), `JetBrains Mono` (code & telemetry).
  - **Motifs**: Geometric laurel wreath + oracle flame SVG emblem, subtle fluted column dividers, Roman numeral badges (`I`, `II`, `III`, `IV`), and clean modern surfaces.

## 2. High-Level Architecture

```
vates/
├── vates/                    # Python package
│   ├── __init__.py           # Version & author metadata (Yahya Taisse)
│   ├── core/                 # Hardware, catalog, HF, downloads, backends, storage, RAG, plugins
│   │   ├── config.py         # Settings, paths (~/.vates), secure HF token storage
│   │   ├── hardware.py       # OS, CPU, RAM, GPU/VRAM (CUDA/ROCm/Metal), disk detection
│   │   ├── catalog.py        # Curated verified HF models + RAM/VRAM compatibility estimator
│   │   ├── huggingface.py    # Live HF Hub search, repo inspection, GGUF quantization discovery
│   │   ├── downloads.py      # Resumable chunked download queue, speed/ETA, checksum, disk check
│   │   ├── storage.py        # SQLite persistence (conversations, branches, presets, RAG, benchmarks)
│   │   ├── rag.py            # Local document parsing (PDF/DOCX/MD/TXT) & vector retrieval
│   │   ├── plugins.py        # Sandboxed local tools (calculator, file reader, code sandbox)
│   │   ├── benchmark.py      # Token/sec & TTFT local benchmarking
│   │   ├── doctor.py         # Environment & GPU/driver diagnostics
│   │   └── backends/         # Pluggable inference engine interface
│   │       ├── base.py       # InferenceBackend ABC, GenerationConfig, StreamChunk
│   │       ├── llamacpp.py   # llama.cpp (llama-cpp-python / llama-server) with GPU offload
│   │       ├── ollama.py     # Optional Ollama adapter
│   │       ├── transformers_backend.py # Optional Hugging Face Transformers adapter
│   │       └── registry.py   # Backend discovery & auto-selection
│   ├── api/                  # FastAPI server + OpenAI-compatible API + SPA static serving
│   │   ├── app.py            # FastAPI lifespan, security headers, static UI mount
│   │   ├── routes_system.py  # Hardware, doctor, settings, privacy, about, benchmarks
│   │   ├── routes_models.py  # Catalog, HF search/inspect, downloads SSE, library, import
│   │   ├── routes_chat.py    # Conversations, streaming SSE chat, compare, RAG, prompts, plugins
│   │   └── routes_openai.py  # /v1/models and /v1/chat/completions (streaming & non-streaming)
│   ├── cli/                  # Typer + Rich + prompt_toolkit terminal interface
│   │   ├── main.py           # CLI entrypoints (serve, chat, models, install, search, doctor, etc.)
│   │   └── tui.py            # Interactive Rich streaming chat with slash commands
│   └── web_dist/             # Built React SPA bundle served directly by FastAPI
├── web/                      # React + Vite + TypeScript + Tailwind frontend source
├── tests/                    # Pytest unit and integration test suite
├── docs/                     # Developer & contributor guides
├── scripts/                  # Linux/macOS & Windows install scripts + SVG asset generators
├── Dockerfile
├── docker-compose.yml
├── Makefile
└── pyproject.toml
```

## 3. Milestones

1. **Milestone 0 — Scaffold & Metadata**: `PLAN.md`, `pyproject.toml`, `LICENSE` (MIT, Yahya Taisse), `.gitignore`, `.env.example`, `Makefile`, SVG brand assets.
2. **Milestone 1 — Core Engine**: Config, hardware detection (NVIDIA CUDA, AMD ROCm, Apple Metal, CPU), verified Hugging Face catalog + compatibility estimator (`runs_great` / `runs_slowly` / `too_large`), HF repo inspector (supporting both `-GGUF` repos and base IDs like `Qwen/Qwen3-8B`), resumable download manager, pluggable inference backends (`llama.cpp`, `Ollama`, `Transformers`), SQLite storage, local RAG, sandboxed plugins, benchmark, and doctor.
3. **Milestone 2 — FastAPI & OpenAI-Compatible API**: Full REST + SSE backend and `/v1/chat/completions` + `/v1/models`.
4. **Milestone 3 — Rich Terminal UI & CLI**: `vates chat`, `vates models`, `vates install`, `vates search`, `vates serve`, `vates hardware`, `vates doctor`, `vates benchmark`, `vates about`.
5. **Milestone 4 — Roman Web UI**: React + TypeScript + Tailwind SPA with Light/Dark Roman themes, English + Arabic (RTL) i18n, onboarding wizard, streaming chat with Markdown/KaTeX/code copy, branching/edit/regenerate, model hub & download queue, compare mode, RAG docs, prompt library, voice I/O, vision input, privacy dashboard, Ctrl+K palette, PWA support.
6. **Milestone 5 — Tests, Packaging, Docker, CI & Docs**: Full pytest suite, Ruff/ESLint checks, CI workflow, Dockerfile/Compose, install scripts, README & docs.
7. **Milestone 6 — End-to-End Verification**: Install a real small GGUF model (`Qwen/Qwen2.5-0.5B-Instruct-GGUF`) on this machine, test Web UI, CLI chat, and OpenAI `/v1/chat/completions` end-to-end.
