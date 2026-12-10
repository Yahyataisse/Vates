"""Resumable download manager with queue, speed/ETA, checksums, disk check, and local import."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import shutil
import time
import uuid
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel, Field

from vates.core.config import ConfigManager
from vates.core.huggingface import HF_WEB_BASE, parse_quantization

DownloadStatus = Literal[
    "queued", "downloading", "paused", "verifying", "completed", "failed", "cancelled"
]


class DownloadJob(BaseModel):
    """State snapshot of a model download task."""

    id: str
    repo_id: str
    filename: str
    mmproj_filename: str | None = None
    dest_path: str
    url: str
    status: DownloadStatus = "queued"
    total_bytes: int = 0
    downloaded_bytes: int = 0
    speed_bps: float = 0.0
    eta_seconds: float | None = None
    progress_pct: float = 0.0
    expected_sha256: str | None = None
    verified_sha256: str | None = None
    error: str | None = None
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)


class DownloadManager:
    """Manages queued, resumable, verified model downloads from Hugging Face."""

    def __init__(
        self,
        config: ConfigManager,
        on_complete: Callable[[DownloadJob], None] | None = None,
    ) -> None:
        self.config = config
        self.on_complete = on_complete
        self.jobs: dict[str, DownloadJob] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._pause_flags: dict[str, bool] = {}
        self._cancel_flags: dict[str, bool] = {}
        self._subscribers: list[asyncio.Queue[dict]] = []
        self._queue_lock = asyncio.Lock()
        self._active_limit = asyncio.Semaphore(1)  # Sequential queue by default for bandwidth stability

    def _safe_dest_path(self, repo_id: str, filename: str) -> Path:
        safe_repo = repo_id.replace("/", "--")
        target_dir = (self.config.models_dir / safe_repo).resolve()
        target_dir.mkdir(parents=True, exist_ok=True)
        clean_name = Path(filename).name
        dest = (target_dir / clean_name).resolve()
        if not str(dest).startswith(str(target_dir)):
            raise ValueError("Invalid destination filename.")
        return dest

    def check_disk_space(self, required_bytes: int) -> tuple[bool, int]:
        """Return (has_enough_space, free_bytes) with a 256 MB safety buffer."""
        self.config.ensure_directories()
        free_bytes = shutil.disk_usage(self.config.models_dir).free
        needed = max(0, required_bytes) + 256 * 1024 * 1024
        return (free_bytes >= needed, free_bytes)

    def _notify(self, job: DownloadJob) -> None:
        job.updated_at = time.time()
        payload = {"type": "download_update", "job": job.model_dump()}
        for q in list(self._subscribers):
            with contextlib.suppress(asyncio.QueueFull):
                q.put_nowait(payload)

    async def subscribe(self) -> AsyncIterator[dict]:
        """Async generator yielding download state changes for SSE clients."""
        queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=200)
        self._subscribers.append(queue)
        try:
            yield {"type": "snapshot", "jobs": [j.model_dump() for j in self.list_jobs()]}
            while True:
                event = await queue.get()
                yield event
        finally:
            if queue in self._subscribers:
                self._subscribers.remove(queue)

    def list_jobs(self) -> list[DownloadJob]:
        return sorted(self.jobs.values(), key=lambda j: j.created_at, reverse=True)

    async def enqueue(
        self,
        repo_id: str,
        filename: str,
        total_bytes: int = 0,
        expected_sha256: str | None = None,
        mmproj_filename: str | None = None,
    ) -> DownloadJob:
        """Validate disk space and enqueue a resumable download job."""
        dest = self._safe_dest_path(repo_id, filename)
        part_path = Path(f"{dest}.part")
        already_bytes = part_path.stat().st_size if part_path.exists() else 0
        remaining_bytes = max(0, total_bytes - already_bytes)
        if total_bytes > 0:
            ok, free_bytes = self.check_disk_space(remaining_bytes)
            if not ok:
                free_gb = free_bytes / (1024**3)
                need_gb = remaining_bytes / (1024**3)
                raise ValueError(
                    f"Insufficient disk space: need {need_gb:.2f} GB (+0.25 GB buffer), "
                    f"only {free_gb:.2f} GB free in {self.config.models_dir}."
                )

        job_id = uuid.uuid4().hex[:12]
        url = f"{HF_WEB_BASE}/{repo_id}/resolve/main/{filename}"
        job = DownloadJob(
            id=job_id,
            repo_id=repo_id,
            filename=Path(filename).name,
            mmproj_filename=mmproj_filename,
            dest_path=str(dest),
            url=url,
            status="queued",
            total_bytes=total_bytes,
            downloaded_bytes=already_bytes,
            expected_sha256=expected_sha256,
        )
        self.jobs[job_id] = job
        self._pause_flags[job_id] = False
        self._cancel_flags[job_id] = False
        self._notify(job)
        self._tasks[job_id] = asyncio.create_task(self._run_job(job_id))
        return job

    async def pause(self, job_id: str) -> DownloadJob:
        job = self.jobs.get(job_id)
        if not job:
            raise KeyError(f"Download job '{job_id}' not found.")
        self._pause_flags[job_id] = True
        if job.status == "queued":
            job.status = "paused"
            self._notify(job)
        return job

    async def resume(self, job_id: str) -> DownloadJob:
        job = self.jobs.get(job_id)
        if not job:
            raise KeyError(f"Download job '{job_id}' not found.")
        if job.status in {"completed", "downloading", "verifying"}:
            return job
        self._pause_flags[job_id] = False
        self._cancel_flags[job_id] = False
        job.status = "queued"
        job.error = None
        self._notify(job)
        self._tasks[job_id] = asyncio.create_task(self._run_job(job_id))
        return job

    async def cancel(self, job_id: str, remove_partial: bool = True) -> DownloadJob:
        job = self.jobs.get(job_id)
        if not job:
            raise KeyError(f"Download job '{job_id}' not found.")
        self._cancel_flags[job_id] = True
        task = self._tasks.get(job_id)
        if task and not task.done():
            task.cancel()
        job.status = "cancelled"
        job.speed_bps = 0.0
        job.eta_seconds = None
        if remove_partial:
            part_path = Path(f"{job.dest_path}.part")
            if part_path.exists():
                part_path.unlink()
        self._notify(job)
        return job

    async def _run_job(self, job_id: str) -> None:
        job = self.jobs[job_id]
        async with self._active_limit:
            if self._cancel_flags.get(job_id):
                return
            if self._pause_flags.get(job_id):
                job.status = "paused"
                self._notify(job)
                return

            dest = Path(job.dest_path)
            part_path = Path(f"{dest}.part")
            if dest.exists() and job.total_bytes > 0 and dest.stat().st_size == job.total_bytes:
                job.downloaded_bytes = job.total_bytes
                job.progress_pct = 100.0
                job.status = "completed"
                self._notify(job)
                if self.on_complete:
                    self.on_complete(job)
                return

            existing = part_path.stat().st_size if part_path.exists() else 0
            headers = {"User-Agent": "Vates/0.1.0"}
            token = self.config.get_hf_token()
            if token:
                headers["Authorization"] = f"Bearer {token}"
            if existing > 0:
                headers["Range"] = f"bytes={existing}-"

            job.status = "downloading"
            job.error = None
            self._notify(job)

            try:
                async with (
                    httpx.AsyncClient(
                        timeout=httpx.Timeout(connect=15.0, read=60.0, write=30.0, pool=15.0),
                        follow_redirects=True,
                    ) as client,
                    client.stream("GET", job.url, headers=headers) as resp,
                ):
                        if resp.status_code in {401, 403}:
                            raise RuntimeError(
                                "Access denied (HTTP 401/403). Check your Hugging Face token and accept the model license."
                            )
                        if resp.status_code == 416:
                            # Already complete on server side
                            existing = part_path.stat().st_size if part_path.exists() else 0
                        else:
                            resp.raise_for_status()
                            is_resume = resp.status_code == 206 and existing > 0
                            if not is_resume:
                                existing = 0
                            content_len = resp.headers.get("Content-Length")
                            if content_len and content_len.isdigit():
                                job.total_bytes = existing + int(content_len)
                            # Re-check disk space once server reveals Content-Length
                            if job.total_bytes > 0:
                                ok, free_b = self.check_disk_space(max(0, job.total_bytes - existing))
                                if not ok:
                                    raise RuntimeError(
                                        f"Insufficient disk space ({free_b / (1024**3):.2f} GB free)."
                                    )

                            mode = "ab" if is_resume else "wb"
                            job.downloaded_bytes = existing
                            last_tick = time.monotonic()
                            bytes_since_tick = 0

                            with part_path.open(mode) as fh:
                                async for chunk in resp.aiter_bytes(chunk_size=1024 * 256):
                                    if self._cancel_flags.get(job_id):
                                        job.status = "cancelled"
                                        job.speed_bps = 0.0
                                        self._notify(job)
                                        return
                                    if self._pause_flags.get(job_id):
                                        job.status = "paused"
                                        job.speed_bps = 0.0
                                        job.eta_seconds = None
                                        self._notify(job)
                                        return
                                    fh.write(chunk)
                                    n = len(chunk)
                                    job.downloaded_bytes += n
                                    bytes_since_tick += n
                                    now = time.monotonic()
                                    dt = now - last_tick
                                    if dt >= 0.35:
                                        speed = bytes_since_tick / dt
                                        job.speed_bps = round(speed, 1)
                                        if job.total_bytes > 0:
                                            job.progress_pct = round(
                                                min(100.0, (job.downloaded_bytes / job.total_bytes) * 100),
                                                2,
                                            )
                                            remaining = max(0, job.total_bytes - job.downloaded_bytes)
                                            job.eta_seconds = round(remaining / speed, 1) if speed > 0 else None
                                        self._notify(job)
                                        last_tick = now
                                        bytes_since_tick = 0

                # Verify checksum if known
                job.status = "verifying"
                job.speed_bps = 0.0
                job.eta_seconds = 0.0
                job.progress_pct = 100.0
                self._notify(job)

                if job.expected_sha256:
                    digest = await asyncio.to_thread(_sha256_file, part_path)
                    job.verified_sha256 = digest
                    if digest.lower() != job.expected_sha256.lower():
                        raise RuntimeError(
                            f"Checksum mismatch! Expected {job.expected_sha256[:12]}…, got {digest[:12]}…."
                        )

                part_path.replace(dest)

                # Optionally fetch companion mmproj for vision models
                if job.mmproj_filename:
                    mm_dest = self._safe_dest_path(job.repo_id, job.mmproj_filename)
                    if not mm_dest.exists():
                        await self._download_simple(
                            f"{HF_WEB_BASE}/{job.repo_id}/resolve/main/{job.mmproj_filename}",
                            mm_dest,
                            token,
                        )

                job.status = "completed"
                self._notify(job)
                if self.on_complete:
                    self.on_complete(job)
            except asyncio.CancelledError:
                job.status = "cancelled"
                self._notify(job)
            except Exception as exc:
                job.status = "failed"
                job.error = str(exc)
                job.speed_bps = 0.0
                job.eta_seconds = None
                self._notify(job)

    async def _download_simple(self, url: str, dest: Path, token: str | None) -> None:
        headers = {"User-Agent": "Vates/0.1.0"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        part = Path(f"{dest}.part")
        async with (
            httpx.AsyncClient(timeout=120.0, follow_redirects=True) as client,
            client.stream("GET", url, headers=headers) as resp,
        ):
                resp.raise_for_status()
                with part.open("wb") as fh:
                    async for chunk in resp.aiter_bytes(chunk_size=1024 * 256):
                        fh.write(chunk)
        part.replace(dest)

    def import_local_gguf(self, source_path: str, copy_to_library: bool = False) -> dict:
        """Validate and import an existing .gguf file on disk."""
        src = Path(source_path).expanduser().resolve()
        if not src.exists() or not src.is_file():
            raise FileNotFoundError(f"Model file not found: {src}")
        if src.suffix.lower() != ".gguf":
            raise ValueError("Only .gguf model files can be imported directly.")
        # Verify GGUF magic header ("GGUF")
        with src.open("rb") as fh:
            magic = fh.read(4)
        if magic != b"GGUF":
            raise ValueError(f"File '{src.name}' does not have a valid GGUF header.")

        target = src
        if copy_to_library:
            local_dir = self.config.models_dir / "local-imports"
            local_dir.mkdir(parents=True, exist_ok=True)
            target = (local_dir / src.name).resolve()
            if src != target:
                shutil.copy2(src, target)

        return {
            "id": f"local/{target.stem}",
            "name": target.stem,
            "repo_id": "local",
            "filename": target.name,
            "path": str(target),
            "size_bytes": target.stat().st_size,
            "quant": parse_quantization(target.name) or "GGUF",
            "backend": "llamacpp",
        }


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while block := fh.read(1024 * 1024):
            h.update(block)
    return h.hexdigest()
