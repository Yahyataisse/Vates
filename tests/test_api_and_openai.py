"""Integration tests for FastAPI REST endpoints and OpenAI-compatible /v1/* API."""

from __future__ import annotations

import json
import time
from pathlib import Path

from fastapi.testclient import TestClient

from vates.api.app import create_app
from vates.core.backends.base import (
    BackendStatus,
    ChatMessage,
    GenerationParams,
    InferenceBackend,
    LoadedModelInfo,
    StreamChunk,
)
from vates.core.hardware import HardwareProfile
from vates.core.runtime import VatesRuntime


class _FakeBackend(InferenceBackend):
    name = "llamacpp"
    supports_gguf = True
    supports_safetensors = False

    def __init__(self) -> None:
        self._info: LoadedModelInfo | None = None

    def status(self, hardware: HardwareProfile) -> BackendStatus:
        return BackendStatus(
            name=self.name,
            available=True,
            supports_gguf=True,
            supports_safetensors=False,
            supports_gpu=False,
            details="Fake test backend",
        )

    async def load(self, model_id, model_name, model_path, hardware, **kwargs) -> LoadedModelInfo:
        self._info = LoadedModelInfo(
            model_id=model_id,
            name=model_name,
            path=model_path,
            backend=self.name,
            context_length=4096,
            gpu_layers=0,
            loaded_at=time.time(),
            rss_mb=128.0,
        )
        return self._info

    async def unload(self) -> None:
        self._info = None

    def current_model(self) -> LoadedModelInfo | None:
        return self._info

    async def generate_stream(self, messages: list[ChatMessage], params: GenerationParams, cancel_event=None):
        reply = f"Salve! Echo: {messages[-1].content}"
        for tok in reply.split(" "):
            yield StreamChunk(delta=tok + " ", done=False, completion_tokens=1, tokens_per_second=50.0)
        yield StreamChunk(
            delta="",
            done=True,
            finish_reason="stop",
            prompt_tokens=10,
            completion_tokens=4,
            tokens_per_second=48.0,
            ttft_ms=12.0,
        )


def _setup_runtime_with_model(tmp_path: Path) -> VatesRuntime:
    rt = VatesRuntime(home=tmp_path)
    fake_gguf = tmp_path / "models" / "test-Q4_K_M.gguf"
    fake_gguf.parent.mkdir(parents=True, exist_ok=True)
    fake_gguf.write_bytes(b"GGUF" + b"\x00" * 64)
    rt.storage.upsert_model(
        {
            "id": "test/tiny:Q4_K_M",
            "name": "Tiny Test",
            "repo_id": "test/tiny",
            "filename": "test-Q4_K_M.gguf",
            "path": str(fake_gguf),
            "size_bytes": fake_gguf.stat().st_size,
            "quant": "Q4_K_M",
            "backend": "llamacpp",
            "is_default": 1,
        }
    )
    rt.backends.register(_FakeBackend())
    return rt


def test_system_privacy_and_settings_masking(tmp_path: Path) -> None:
    rt = _setup_runtime_with_model(tmp_path)
    app = create_app(rt)
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        about = client.get("/api/about").json()
        assert about["author"] == "Yahya Taisse"
        assert about["license"] == "MIT"

        patched = client.patch("/api/settings", json={"hf_token": "hf_secret_1234567890"}).json()
        assert patched["hf_token_configured"] is True
        assert "secret" not in (patched["hf_token_masked"] or "")

        privacy = client.get("/api/privacy").json()
        assert privacy["local_only_inference"] is True
        assert privacy["telemetry_enabled"] is False
    rt.close()


def test_chat_stream_and_openai_completions(tmp_path: Path) -> None:
    rt = _setup_runtime_with_model(tmp_path)
    app = create_app(rt)
    with TestClient(app) as client:
        # 1. OpenAI /v1/models
        mods = client.get("/v1/models").json()
        assert mods["object"] == "list"
        assert mods["data"][0]["id"] == "test/tiny:Q4_K_M"

        # 2. OpenAI non-streaming /v1/chat/completions
        comp = client.post(
            "/v1/chat/completions",
            json={
                "model": "test/tiny:Q4_K_M",
                "messages": [{"role": "user", "content": "Roma"}],
                "stream": False,
            },
        ).json()
        assert "Salve! Echo: Roma" in comp["choices"][0]["message"]["content"]

        # 3. OpenAI streaming /v1/chat/completions
        with client.stream(
            "POST",
            "/v1/chat/completions",
            json={
                "model": "test/tiny:Q4_K_M",
                "messages": [{"role": "user", "content": "Stream"}],
                "stream": True,
            },
        ) as resp:
            body = "".join(resp.iter_text())
            assert "data: [DONE]" in body

        # 4. Vates SSE chat stream
        conv = client.post("/api/conversations", json={"title": "Test Forum"}).json()
        with client.stream(
            "POST",
            "/api/chat/stream",
            json={"conversation_id": conv["id"], "message": "Hello Oracle"},
        ) as resp:
            events = [
                json.loads(line[5:].strip())
                for line in resp.iter_lines()
                if line.startswith("data:")
            ]
        assert any(e["type"] == "done" for e in events)
    rt.close()
