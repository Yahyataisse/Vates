# Changelog

## [0.1.0] - 2026-12-10

### Added
- Initial public release of **Vates** (*Vox Localis, Ratio Libera*) by Yahya Taisse.
- Cross-platform hardware detection (OS, CPU, RAM, NVIDIA CUDA, AMD ROCm, Apple Metal, disk space).
- Curated catalog of 20 verified Hugging Face GGUF models with hardware compatibility classification (`runs_great`, `runs_slowly`, `too_large`).
- Live Hugging Face Hub search & manual repo ID inspector (supports both `-GGUF` repos and base repos like `Qwen/Qwen3-8B`).
- Resumable download queue with speed, ETA, pause/resume/cancel, disk space check, and SHA-256 verification.
- Pluggable inference backends (`llama.cpp` primary, plus `Ollama` and `Transformers` adapters).
- Modern Roman-inspired React Web UI with Dark/Light themes, English + Arabic (RTL) i18n, PWA support, streaming Markdown/KaTeX/code copy, branching, compare mode, RAG documents, prompt library, local memory, sandboxed tools, benchmarks, privacy dashboard, and `Ctrl+K` command palette.
- Rich terminal CLI (`vates chat`, `vates models`, `vates install`, `vates search`, `vates serve`, `vates hardware`, `vates doctor`, `vates benchmark`, `vates about`).
- OpenAI-compatible `/v1/models` and `/v1/chat/completions` streaming & non-streaming API.
