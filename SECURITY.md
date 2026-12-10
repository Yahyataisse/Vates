# Security Policy

## Local-First Security Model

Vates is designed to keep your data, prompts, documents, and Hugging Face credentials strictly on your own machine:

- The API & Web UI bind to `127.0.0.1` by default.
- Zero telemetry, analytics, or outbound inference calls.
- Hugging Face tokens are stored locally in `~/.vates/hf_token` with `0600` permissions, masked in UI/API responses, and never logged.
- Local `.gguf` imports validate the GGUF magic header (`GGUF`). Vates avoids `pickle`-based arbitrary code execution on untrusted weights.
- The `code_runner` plugin executes in an isolated temporary working directory with AST restrictions blocking `os`, `subprocess`, `socket`, `eval`, `exec`, and `open`.

## Reporting a Vulnerability

Please report security vulnerabilities responsibly via GitHub Security Advisories or directly to **Yahya Taisse** instead of opening a public issue with exploit details.
