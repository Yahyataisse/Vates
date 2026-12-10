"""Tests for Hugging Face repo validation, inspection, download manager, and local GGUF import."""

from __future__ import annotations

import hashlib
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from vates.core.config import ConfigManager
from vates.core.downloads import DownloadManager
from vates.core.huggingface import inspect_repo, parse_quantization, validate_repo_id


def test_validate_repo_id() -> None:
    assert validate_repo_id("Qwen/Qwen3-8B") == "Qwen/Qwen3-8B"
    assert validate_repo_id("https://huggingface.co/Qwen/Qwen3-8B/") == "Qwen/Qwen3-8B"
    with pytest.raises(ValueError):
        validate_repo_id("invalid-repo")


def test_parse_quantization() -> None:
    assert parse_quantization("Qwen3-8B-Q4_K_M.gguf") == "Q4_K_M"
    assert parse_quantization("Llama-3.2-1B-IQ4_XS.gguf") == "IQ4_XS"
    assert parse_quantization("model-q8_0.gguf") == "Q8_0"


@pytest.mark.asyncio
async def test_inspect_repo_base_suggests_gguf() -> None:
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "gated": False,
        "private": False,
        "tags": ["license:apache-2.0"],
        "siblings": [{"rfilename": "model.safetensors", "size": 1000}],
    }
    mock_resp.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.get.return_value = mock_resp

    with (
        patch("vates.core.huggingface.httpx.AsyncClient", return_value=mock_client),
        patch("vates.core.huggingface.search_models", new=AsyncMock(return_value=[])),
    ):
        res = await inspect_repo("Qwen/Qwen3-8B")
    assert res.exists is True
    assert res.gguf_files == []


def test_import_local_gguf_validates_magic(tmp_path: Path) -> None:
    cfg = ConfigManager(home=tmp_path)
    dm = DownloadManager(cfg)

    bad = tmp_path / "fake.gguf"
    bad.write_bytes(b"NOTG")
    with pytest.raises(ValueError, match="valid GGUF header"):
        dm.import_local_gguf(str(bad))

    good = tmp_path / "tiny-Q4_K_M.gguf"
    good.write_bytes(b"GGUF\x03\x00\x00\x00testpayload")
    meta = dm.import_local_gguf(str(good), copy_to_library=True)
    assert meta["quant"] == "Q4_K_M"
    assert Path(meta["path"]).exists()


@pytest.mark.asyncio
async def test_download_manager_streams_and_verifies_sha256(tmp_path: Path) -> None:
    cfg = ConfigManager(home=tmp_path)
    completed: list[str] = []
    dm = DownloadManager(cfg, on_complete=lambda j: completed.append(j.id))

    payload = b"GGUF" + b"abcdef1234" * 200
    expected_sha = hashlib.sha256(payload).hexdigest()

    class _FakeStreamResp:
        status_code = 200
        headers = {"Content-Length": str(len(payload))}

        def raise_for_status(self) -> None:
            return None

        async def aiter_bytes(self, chunk_size: int = 1024):
            for i in range(0, len(payload), 500):
                yield payload[i : i + 500]

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    class _FakeClient:
        def stream(self, method: str, url: str, headers=None):
            return _FakeStreamResp()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    with patch("vates.core.downloads.httpx.AsyncClient", return_value=_FakeClient()):
        job = await dm.enqueue(
            repo_id="test/tiny-GGUF",
            filename="tiny-Q4_K_M.gguf",
            total_bytes=len(payload),
            expected_sha256=expected_sha,
        )
        await dm._tasks[job.id]

    assert dm.jobs[job.id].status == "completed"
    assert dm.jobs[job.id].verified_sha256 == expected_sha
    assert Path(dm.jobs[job.id].dest_path).read_bytes() == payload
    assert completed == [job.id]
