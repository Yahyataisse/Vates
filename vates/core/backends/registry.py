"""Pluggable backend registry and hardware-aware auto-selector."""

from __future__ import annotations

from vates.core.backends.base import BackendStatus, InferenceBackend, LoadedModelInfo
from vates.core.backends.llamacpp import LlamaCppBackend
from vates.core.backends.ollama import OllamaBackend
from vates.core.backends.transformers_backend import TransformersBackend
from vates.core.config import ConfigManager
from vates.core.hardware import HardwareProfile


class BackendRegistry:
    """Discovers, selects, and manages active inference backends."""

    def __init__(self, config: ConfigManager) -> None:
        self.config = config
        self.backends: dict[str, InferenceBackend] = {
            "llamacpp": LlamaCppBackend(),
            "ollama": OllamaBackend(base_url=config.settings.ollama_url),
            "transformers": TransformersBackend(),
        }
        self._active_name: str | None = None

    def register(self, backend: InferenceBackend) -> None:
        """Register an additional custom backend plugin."""
        self.backends[backend.name] = backend

    def list_statuses(self, hardware: HardwareProfile) -> list[BackendStatus]:
        """Return availability statuses for all registered backends."""
        return [b.status(hardware) for b in self.backends.values()]

    def select_backend(
        self,
        hardware: HardwareProfile,
        preferred: str = "auto",
        model_path: str | None = None,
    ) -> InferenceBackend:
        """Select the best available backend for the given model and hardware."""
        if preferred != "auto" and preferred in self.backends:
            cand = self.backends[preferred]
            if cand.status(hardware).available:
                return cand

        is_gguf = (model_path or "").lower().endswith(".gguf")
        order = ["llamacpp", "ollama", "transformers"] if is_gguf or not model_path else [
            "transformers",
            "llamacpp",
            "ollama",
        ]
        for name in order:
            backend = self.backends[name]
            if backend.status(hardware).available:
                return backend
        return self.backends["llamacpp"]

    async def load_model(
        self,
        model_id: str,
        model_name: str,
        model_path: str,
        hardware: HardwareProfile,
        preferred_backend: str = "auto",
        context_length: int | None = None,
        gpu_layers: int | None = None,
        threads: int | None = None,
        mmproj_path: str | None = None,
    ) -> LoadedModelInfo:
        """Unload any active model and load the requested model on the best backend."""
        await self.unload()
        backend = self.select_backend(hardware, preferred=preferred_backend, model_path=model_path)
        info = await backend.load(
            model_id=model_id,
            model_name=model_name,
            model_path=model_path,
            hardware=hardware,
            context_length=context_length or self.config.settings.context_length,
            gpu_layers=self.config.settings.gpu_layers if gpu_layers is None else gpu_layers,
            threads=self.config.settings.threads if threads is None else threads,
            mmproj_path=mmproj_path,
        )
        self._active_name = backend.name
        return info

    async def unload(self) -> None:
        """Unload whichever backend currently holds a model."""
        for backend in self.backends.values():
            if backend.current_model() is not None:
                await backend.unload()
        self._active_name = None

    def active_backend(self) -> InferenceBackend | None:
        if self._active_name and self._active_name in self.backends:
            b = self.backends[self._active_name]
            if b.current_model() is not None:
                return b
        for b in self.backends.values():
            if b.current_model() is not None:
                return b
        return None

    def current_model(self) -> LoadedModelInfo | None:
        b = self.active_backend()
        return b.current_model() if b else None
