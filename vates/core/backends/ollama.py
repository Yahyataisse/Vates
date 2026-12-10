"""Optional local Ollama backend adapter."""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx

from vates.core.backends.base import (
    BackendStatus,
    ChatMessage,
    GenerationParams,
    InferenceBackend,
    LoadedModelInfo,
    StreamChunk,
)
from vates.core.hardware import HardwareProfile


class OllamaBackend(InferenceBackend):
    """Connects to a local Ollama daemon when available."""

    name = "ollama"
    supports_gguf = True
    supports_safetensors = False

    def __init__(self, base_url: str = "http://127.0.0.1:11434") -> None:
        self.base_url = base_url.rstrip("/")
        self._info: LoadedModelInfo | None = None

    def status(self, hardware: HardwareProfile) -> BackendStatus:
        try:
            with httpx.Client(timeout=1.5) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                if resp.status_code == 200:
                    count = len(resp.json().get("models", []))
                    return BackendStatus(
                        name=self.name,
                        available=True,
                        supports_gguf=True,
                        supports_safetensors=False,
                        supports_gpu=True,
                        details=f"Local Ollama daemon reachable ({count} models)",
                    )
        except Exception:
            pass
        return BackendStatus(
            name=self.name,
            available=False,
            supports_gguf=True,
            supports_safetensors=False,
            supports_gpu=True,
            details=f"Ollama daemon not running at {self.base_url}",
        )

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
        self._info = LoadedModelInfo(
            model_id=model_id,
            name=model_name,
            path=model_path,
            backend=self.name,
            context_length=context_length,
            gpu_layers=gpu_layers,
            loaded_at=time.time(),
        )
        return self._info

    async def unload(self) -> None:
        self._info = None

    def current_model(self) -> LoadedModelInfo | None:
        return self._info

    async def generate_stream(
        self,
        messages: list[ChatMessage],
        params: GenerationParams,
        cancel_event: Any = None,
    ) -> AsyncIterator[StreamChunk]:
        if self._info is None:
            raise RuntimeError("No Ollama model selected.")

        payload = {
            "model": self._info.model_id,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
            "options": {
                "temperature": params.temperature,
                "top_p": params.top_p,
                "top_k": params.top_k,
                "num_predict": params.max_tokens,
                "repeat_penalty": params.repeat_penalty,
                "num_ctx": params.context_length,
            },
        }
        started = time.perf_counter()
        first_token: float | None = None
        tokens = 0

        async with (
            httpx.AsyncClient(timeout=120.0) as client,
            client.stream("POST", f"{self.base_url}/api/chat", json=payload) as resp,
        ):
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if cancel_event is not None and cancel_event.is_set():
                        yield StreamChunk(delta="", done=True, finish_reason="cancelled")
                        return
                    if not line.strip():
                        continue
                    data = json.loads(line)
                    text = (data.get("message") or {}).get("content") or ""
                    if text:
                        if first_token is None:
                            first_token = time.perf_counter()
                        tokens += 1
                        elapsed = max(0.001, time.perf_counter() - first_token)
                        yield StreamChunk(
                            delta=text,
                            done=False,
                            completion_tokens=tokens,
                            tokens_per_second=round(tokens / elapsed, 2),
                        )
                    if data.get("done"):
                        eval_count = int(data.get("eval_count") or tokens)
                        eval_dur = (data.get("eval_duration") or 1) / 1e9
                        yield StreamChunk(
                            delta="",
                            done=True,
                            finish_reason="stop",
                            prompt_tokens=int(data.get("prompt_eval_count") or 0),
                            completion_tokens=eval_count,
                            tokens_per_second=round(eval_count / max(0.001, eval_dur), 2),
                            ttft_ms=round(((first_token or started) - started) * 1000, 1),
                        )
                        return
