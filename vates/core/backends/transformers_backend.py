"""Optional Hugging Face Transformers backend adapter."""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import AsyncIterator
from typing import Any

from vates.core.backends.base import (
    BackendStatus,
    ChatMessage,
    GenerationParams,
    InferenceBackend,
    LoadedModelInfo,
    StreamChunk,
)
from vates.core.hardware import HardwareProfile


class TransformersBackend(InferenceBackend):
    """Optional PyTorch + Transformers backend for non-GGUF Hugging Face models."""

    name = "transformers"
    supports_gguf = False
    supports_safetensors = True

    def __init__(self) -> None:
        self._model: Any = None
        self._tokenizer: Any = None
        self._info: LoadedModelInfo | None = None

    def _is_installed(self) -> bool:
        try:
            import torch  # noqa: F401
            import transformers  # noqa: F401

            return True
        except ImportError:
            return False

    def status(self, hardware: HardwareProfile) -> BackendStatus:
        installed = self._is_installed()
        return BackendStatus(
            name=self.name,
            available=installed,
            supports_gguf=False,
            supports_safetensors=True,
            supports_gpu=hardware.best_accelerator != "cpu",
            details=(
                "Transformers + PyTorch ready"
                if installed
                else "Optional dependencies missing (install with: pip install 'vates[transformers]')"
            ),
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
        if not self._is_installed():
            raise RuntimeError("Transformers backend requires 'vates[transformers]'.")

        def _load_sync() -> tuple[Any, Any]:
            from transformers import AutoModelForCausalLM, AutoTokenizer

            tok = AutoTokenizer.from_pretrained(model_path, local_files_only=True)
            mdl = AutoModelForCausalLM.from_pretrained(
                model_path, device_map="auto", local_files_only=True
            )
            return tok, mdl

        self._tokenizer, self._model = await asyncio.to_thread(_load_sync)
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
        self._model = None
        self._tokenizer = None
        self._info = None

    def current_model(self) -> LoadedModelInfo | None:
        return self._info

    async def generate_stream(
        self,
        messages: list[ChatMessage],
        params: GenerationParams,
        cancel_event: Any = None,
    ) -> AsyncIterator[StreamChunk]:
        if self._model is None or self._tokenizer is None:
            raise RuntimeError("No model loaded in TransformersBackend.")

        from transformers import TextIteratorStreamer

        prompt = "\n".join(f"{m.role}: {m.content}" for m in messages) + "\nassistant:"
        inputs = self._tokenizer(prompt, return_tensors="pt").to(self._model.device)
        streamer = TextIteratorStreamer(
            self._tokenizer, skip_prompt=True, skip_special_tokens=True
        )
        gen_kwargs = {
            **inputs,
            "max_new_tokens": params.max_tokens,
            "temperature": max(0.01, params.temperature),
            "top_p": params.top_p,
            "do_sample": params.temperature > 0,
            "streamer": streamer,
        }
        thread = threading.Thread(target=self._model.generate, kwargs=gen_kwargs, daemon=True)
        thread.start()

        started = time.perf_counter()
        first_tok: float | None = None
        tokens = 0
        for text in streamer:
            if cancel_event is not None and cancel_event.is_set():
                yield StreamChunk(delta="", done=True, finish_reason="cancelled")
                return
            if text:
                if first_tok is None:
                    first_tok = time.perf_counter()
                tokens += 1
                elapsed = max(0.001, time.perf_counter() - first_tok)
                yield StreamChunk(
                    delta=text,
                    done=False,
                    completion_tokens=tokens,
                    tokens_per_second=round(tokens / elapsed, 2),
                )
        total = max(0.001, time.perf_counter() - (first_tok or started))
        yield StreamChunk(
            delta="",
            done=True,
            finish_reason="stop",
            completion_tokens=tokens,
            tokens_per_second=round(tokens / total, 2),
        )
