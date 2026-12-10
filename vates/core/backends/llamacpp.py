"""llama.cpp inference backend using llama-cpp-python with optional GPU offload."""

from __future__ import annotations

import asyncio
import os
import threading
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import psutil

from vates.core.backends.base import (
    BackendStatus,
    ChatMessage,
    GenerationParams,
    InferenceBackend,
    LoadedModelInfo,
    StreamChunk,
)
from vates.core.hardware import HardwareProfile


class LlamaCppBackend(InferenceBackend):
    """Primary GGUF local inference engine powered by llama.cpp."""

    name = "llamacpp"
    supports_gguf = True
    supports_safetensors = False

    def __init__(self) -> None:
        self._llm: Any = None
        self._info: LoadedModelInfo | None = None
        self._lock = threading.Lock()

    def _is_installed(self) -> bool:
        try:
            import llama_cpp  # noqa: F401

            return True
        except ImportError:
            return False

    def _supports_gpu_offload(self) -> bool:
        try:
            import llama_cpp

            fn = getattr(llama_cpp, "llama_supports_gpu_offload", None)
            if callable(fn):
                return bool(fn())
        except Exception:
            pass
        return False

    def status(self, hardware: HardwareProfile) -> BackendStatus:
        installed = self._is_installed()
        gpu_offload = self._supports_gpu_offload() if installed else False
        if not installed:
            return BackendStatus(
                name=self.name,
                available=False,
                supports_gguf=True,
                supports_safetensors=False,
                supports_gpu=False,
                details="llama-cpp-python is not installed. Run: pip install 'vates[llamacpp]'",
            )
        accel = hardware.best_accelerator.upper() if gpu_offload else "CPU"
        return BackendStatus(
            name=self.name,
            available=True,
            supports_gguf=True,
            supports_safetensors=False,
            supports_gpu=gpu_offload,
            details=f"llama-cpp-python ready (offload={accel})",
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
        path = Path(model_path).expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(f"Model file not found: {path}")

        await self.unload()

        n_threads = threads if threads > 0 else max(1, min(hardware.cpu_cores_physical, 12))
        gpu_supported = self._supports_gpu_offload() and hardware.best_accelerator != "cpu"
        effective_gpu_layers = gpu_layers if gpu_supported else 0

        def _load_sync() -> Any:
            from llama_cpp import Llama

            kwargs: dict[str, Any] = {
                "model_path": str(path),
                "n_ctx": context_length,
                "n_threads": n_threads,
                "n_gpu_layers": effective_gpu_layers,
                "verbose": False,
            }
            if mmproj_path and Path(mmproj_path).exists():
                try:
                    from llama_cpp.llama_chat_format import Llava15ChatHandler

                    kwargs["chat_handler"] = Llava15ChatHandler(clip_model_path=mmproj_path)
                except Exception:
                    pass
            return Llama(**kwargs)

        self._llm = await asyncio.to_thread(_load_sync)
        rss_mb = round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 1)
        self._info = LoadedModelInfo(
            model_id=model_id,
            name=model_name,
            path=str(path),
            backend=self.name,
            context_length=context_length,
            gpu_layers=effective_gpu_layers,
            loaded_at=time.time(),
            rss_mb=rss_mb,
        )
        return self._info

    async def unload(self) -> None:
        if self._llm is not None:
            with self._lock:
                self._llm = None
                self._info = None

    def current_model(self) -> LoadedModelInfo | None:
        if self._info is not None:
            self._info.rss_mb = round(
                psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 1
            )
        return self._info

    def _format_messages(self, messages: list[ChatMessage]) -> list[dict[str, Any]]:
        formatted: list[dict[str, Any]] = []
        for msg in messages:
            if msg.images:
                parts: list[dict[str, Any]] = [{"type": "text", "text": msg.content}]
                for img in msg.images:
                    parts.append({"type": "image_url", "image_url": {"url": img}})
                formatted.append({"role": msg.role, "content": parts})
            else:
                formatted.append({"role": msg.role, "content": msg.content})
        return formatted

    async def generate_stream(
        self,
        messages: list[ChatMessage],
        params: GenerationParams,
        cancel_event: asyncio.Event | None = None,
    ) -> AsyncIterator[StreamChunk]:
        if self._llm is None:
            raise RuntimeError("No model is currently loaded in LlamaCppBackend.")

        queue: asyncio.Queue[StreamChunk | Exception | None] = asyncio.Queue()
        loop = asyncio.get_running_loop()
        formatted_messages = self._format_messages(messages)

        def _worker() -> None:
            started = time.perf_counter()
            first_token_time: float | None = None
            completion_tokens = 0
            prompt_tokens = sum(max(1, len(m.content) // 4) for m in messages)

            try:
                with self._lock:
                    if self._llm is None:
                        raise RuntimeError("Model was unloaded during generation.")
                    kwargs: dict[str, Any] = {
                        "messages": formatted_messages,
                        "temperature": params.temperature,
                        "top_p": params.top_p,
                        "top_k": params.top_k,
                        "max_tokens": params.max_tokens,
                        "repeat_penalty": params.repeat_penalty,
                        "stream": True,
                    }
                    if params.seed is not None:
                        kwargs["seed"] = params.seed
                    if params.stop:
                        kwargs["stop"] = params.stop

                    stream = self._llm.create_chat_completion(**kwargs)
                    finish_reason = "stop"
                    for item in stream:
                        if cancel_event is not None and cancel_event.is_set():
                            finish_reason = "cancelled"
                            break
                        choices = item.get("choices") or []
                        if not choices:
                            continue
                        choice = choices[0]
                        delta_obj = choice.get("delta") or {}
                        text = delta_obj.get("content") or ""
                        if choice.get("finish_reason"):
                            finish_reason = str(choice["finish_reason"])
                        if text:
                            if first_token_time is None:
                                first_token_time = time.perf_counter()
                            completion_tokens += 1
                            elapsed = max(0.001, time.perf_counter() - (first_token_time or started))
                            tps = round(completion_tokens / elapsed, 2)
                            loop.call_soon_threadsafe(
                                queue.put_nowait,
                                StreamChunk(
                                    delta=text,
                                    done=False,
                                    completion_tokens=completion_tokens,
                                    prompt_tokens=prompt_tokens,
                                    tokens_per_second=tps,
                                    ttft_ms=round(((first_token_time or started) - started) * 1000, 1),
                                ),
                            )
                total_gen_time = max(0.001, time.perf_counter() - (first_token_time or started))
                final_tps = round(completion_tokens / total_gen_time, 2) if completion_tokens else 0.0
                ttft = (
                    round((first_token_time - started) * 1000, 1)
                    if first_token_time is not None
                    else round((time.perf_counter() - started) * 1000, 1)
                )
                loop.call_soon_threadsafe(
                    queue.put_nowait,
                    StreamChunk(
                        delta="",
                        done=True,
                        finish_reason=finish_reason,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        tokens_per_second=final_tps,
                        ttft_ms=ttft,
                    ),
                )
            except Exception as exc:
                loop.call_soon_threadsafe(queue.put_nowait, exc)
            finally:
                loop.call_soon_threadsafe(queue.put_nowait, None)

        thread = threading.Thread(target=_worker, daemon=True)
        thread.start()

        while True:
            item = await queue.get()
            if item is None:
                break
            if isinstance(item, Exception):
                raise item
            yield item
