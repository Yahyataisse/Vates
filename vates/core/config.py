"""Configuration and secure credential storage for Vates."""

from __future__ import annotations

import contextlib
import json
import os
import stat
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


def default_vates_home() -> Path:
    """Return the configured Vates data directory (~/.vates by default)."""
    env_home = os.environ.get("VATES_HOME")
    if env_home:
        return Path(env_home).expanduser().resolve()
    return (Path.home() / ".vates").resolve()


class VatesSettings(BaseModel):
    """Persisted user configuration for Vates."""

    models_dir: str = Field(default="")
    host: str = Field(default="127.0.0.1")
    port: int = Field(default=8420, ge=1, le=65535)
    default_backend: Literal["auto", "llamacpp", "ollama", "transformers"] = "auto"
    default_model_id: str | None = None
    context_length: int = Field(default=4096, ge=512, le=131072)
    gpu_layers: int = Field(default=-1, ge=-1, le=512)
    threads: int = Field(default=0, ge=0, le=256)
    theme: Literal["dark", "light"] = "dark"
    language: Literal["en", "ar"] = "en"
    ollama_url: str = "http://127.0.0.1:11434"
    allow_web_search_plugin: bool = False
    auto_check_updates: bool = False
    enable_memory: bool = True
    onboarding_completed: bool = False


class ConfigManager:
    """Manages local Vates directories, JSON settings, and secure HF token."""

    def __init__(self, home: Path | None = None) -> None:
        self.home: Path = (home or default_vates_home()).resolve()
        self.home.mkdir(parents=True, exist_ok=True)
        self.config_path = self.home / "config.json"
        self.token_path = self.home / "hf_token"
        self.db_path = self.home / "vates.db"
        self.rag_dir = self.home / "rag_docs"
        self.logs_dir = self.home / "logs"
        self._settings = self._load_settings()
        self.ensure_directories()

    def ensure_directories(self) -> None:
        """Create required local subdirectories if missing."""
        self.home.mkdir(parents=True, exist_ok=True)
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.rag_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)

    @property
    def models_dir(self) -> Path:
        """Directory where GGUF and local models are stored."""
        if self._settings.models_dir:
            return Path(self._settings.models_dir).expanduser().resolve()
        return (self.home / "models").resolve()

    @property
    def settings(self) -> VatesSettings:
        """Current persisted settings."""
        return self._settings

    def _load_settings(self) -> VatesSettings:
        if self.config_path.exists():
            try:
                raw = json.loads(self.config_path.read_text(encoding="utf-8"))
                settings = VatesSettings(**raw)
            except Exception:
                settings = VatesSettings()
        else:
            settings = VatesSettings()

        # Apply environment variable overrides when set
        if os.environ.get("VATES_HOST"):
            settings.host = os.environ["VATES_HOST"]
        if os.environ.get("VATES_PORT"):
            with contextlib.suppress(ValueError):
                settings.port = int(os.environ["VATES_PORT"])
        if os.environ.get("VATES_BACKEND") in {"auto", "llamacpp", "ollama", "transformers"}:
            settings.default_backend = os.environ["VATES_BACKEND"]  # type: ignore[assignment]
        if os.environ.get("VATES_OLLAMA_URL"):
            settings.ollama_url = os.environ["VATES_OLLAMA_URL"]
        if os.environ.get("VATES_LANGUAGE") in {"en", "ar"}:
            settings.language = os.environ["VATES_LANGUAGE"]  # type: ignore[assignment]
        if not settings.models_dir:
            settings.models_dir = str((self.home / "models").resolve())
        return settings

    def update_settings(self, updates: dict) -> VatesSettings:
        """Validate, apply, and persist partial settings updates."""
        merged = self._settings.model_dump()
        for key, value in updates.items():
            if key in merged and value is not None:
                merged[key] = value
        self._settings = VatesSettings(**merged)
        self.ensure_directories()
        self.config_path.write_text(
            json.dumps(self._settings.model_dump(), indent=2), encoding="utf-8"
        )
        return self._settings

    def get_hf_token(self) -> str | None:
        """Retrieve Hugging Face token from env or chmod-600 local file (never logged)."""
        env_tok = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")
        if env_tok:
            return env_tok.strip()
        if self.token_path.exists():
            tok = self.token_path.read_text(encoding="utf-8").strip()
            return tok or None
        return None

    def set_hf_token(self, token: str | None) -> None:
        """Store or clear the local Hugging Face token with restrictive permissions."""
        if not token or not token.strip():
            if self.token_path.exists():
                self.token_path.unlink()
            return
        self.token_path.write_text(token.strip(), encoding="utf-8")
        with contextlib.suppress(OSError):
            os.chmod(self.token_path, stat.S_IRUSR | stat.S_IWUSR)

    def masked_hf_token(self) -> str | None:
        """Return a safe masked representation of the stored HF token for UI display."""
        tok = self.get_hf_token()
        if not tok:
            return None
        if len(tok) <= 8:
            return "••••"
        return f"{tok[:4]}••••{tok[-4:]}"
