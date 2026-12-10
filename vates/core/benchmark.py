"""Local speed benchmarking for installed models."""

from __future__ import annotations

import os

import psutil

from vates.core.backends.base import ChatMessage, GenerationParams
from vates.core.backends.registry import BackendRegistry
from vates.core.hardware import HardwareProfile
from vates.core.storage import StorageManager

BENCHMARK_PROMPT = (
    "Explain in three concise bullet points why local-first open-source AI "
    "empowers privacy, reliability, and developer autonomy."
)


async def run_benchmark(
    model_id: str,
    storage: StorageManager,
    backends: BackendRegistry,
    hardware: HardwareProfile,
    max_tokens: int = 96,
) -> dict:
    """Load the target model if needed, measure TTFT and tok/s, and save results."""
    model = storage.get_model(model_id)
    if not model:
        raise KeyError(f"Model '{model_id}' is not installed.")

    current = backends.current_model()
    if not current or current.model_id != model_id:
        await backends.load_model(
            model_id=model["id"],
            model_name=model["name"],
            model_path=model["path"],
            hardware=hardware,
            preferred_backend=model.get("backend", "auto"),
            mmproj_path=model.get("mmproj_path"),
        )

    backend = backends.active_backend()
    if backend is None:
        raise RuntimeError("No active inference backend available.")

    messages = [
        ChatMessage(role="system", content="You are a concise assistant."),
        ChatMessage(role="user", content=BENCHMARK_PROMPT),
    ]
    params = GenerationParams(temperature=0.2, max_tokens=max_tokens)

    prompt_tokens = 0
    completion_tokens = 0
    ttft_ms = 0.0
    tps = 0.0
    async for chunk in backend.generate_stream(messages, params):
        if chunk.done:
            prompt_tokens = chunk.prompt_tokens
            completion_tokens = chunk.completion_tokens
            ttft_ms = chunk.ttft_ms or 0.0
            tps = chunk.tokens_per_second

    ram_mb = round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 1)
    return storage.save_benchmark(
        {
            "model_id": model["id"],
            "model_name": model["name"],
            "backend": backend.name,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "ttft_ms": ttft_ms,
            "tokens_per_sec": tps,
            "ram_mb": ram_mb,
        }
    )
