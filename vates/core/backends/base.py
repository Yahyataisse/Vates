"""Pluggable local inference backend abstraction."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import Any, Literal

from pydantic import BaseModel, Field

from vates.core.hardware import HardwareProfile


class ChatMessage(BaseModel):
    """Unified chat message supporting text and optional base64/data-URI images."""

    role: Literal["system", "user", "assistant", "tool"]
    content: str
    images: list[str] = Field(default_factory=list)
    name: str | None = None


class GenerationParams(BaseModel):
    """Sampling and runtime generation parameters."""

    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    top_p: float = Field(default=0.9, ge=0.0, le=1.0)
    top_k: int = Field(default=40, ge=0, le=500)
    max_tokens: int = Field(default=1024, ge=1, le=32768)
    context_length: int = Field(default=4096, ge=512, le=131072)
    repeat_penalty: float = Field(default=1.1, ge=0.5, le=2.0)
    seed: int | None = None
    stop: list[str] = Field(default_factory=list)


class StreamChunk(BaseModel):
    """Incremental generation chunk emitted during streaming."""

    delta: str = ""
    done: bool = False
    finish_reason: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    tokens_per_second: float = 0.0
    ttft_ms: float | None = None


class LoadedModelInfo(BaseModel):
    """Information about the currently loaded model in memory."""

    model_id: str
    name: str
    path: str
    backend: str
    context_length: int
    gpu_layers: int
    loaded_at: float
    rss_mb: float = 0.0


class BackendStatus(BaseModel):
    """Availability report for an inference backend."""

    name: str
    available: bool
    supports_gguf: bool
    supports_safetensors: bool
    supports_gpu: bool
    details: str


class InferenceBackend(ABC):
    """Abstract base class implemented by all Vates inference backends."""

    name: str = "base"
    supports_gguf: bool = False
    supports_safetensors: bool = False

    @abstractmethod
    def status(self, hardware: HardwareProfile) -> BackendStatus:
        """Report whether this backend is installed and ready on the host."""

    @abstractmethod
    async def load(
        self,
        model_id: str,
        model_name: str,
        model_path: str,
        hardware: HardwareProfile,
        context_length: int = 4096,
        gpu_layers: int = -1,
        threads: int = 0,
        mmproj_path: str | None = None,
    ) -> LoadedModelInfo:
        """Load the model into memory."""

    @abstractmethod
    async def unload(self) -> None:
        """Unload the currently loaded model and free RAM/VRAM."""

    @abstractmethod
    def current_model(self) -> LoadedModelInfo | None:
        """Return currently loaded model info, if any."""

    @abstractmethod
    async def generate_stream(
        self,
        messages: list[ChatMessage],
        params: GenerationParams,
        cancel_event: Any = None,
    ) -> AsyncIterator[StreamChunk]:
        """Yield streamed response tokens and final telemetry."""
        if False:  # pragma: no cover
            yield StreamChunk()
