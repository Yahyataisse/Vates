"""Unified runtime container wiring Vates core subsystems together."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from vates.core.backends.registry import BackendRegistry
from vates.core.catalog import CURATED_CATALOG, evaluate_catalog
from vates.core.config import ConfigManager
from vates.core.downloads import DownloadJob, DownloadManager
from vates.core.hardware import HardwareProfile, detect_hardware
from vates.core.huggingface import parse_quantization
from vates.core.plugins import PluginManager
from vates.core.rag import LocalRAGEngine
from vates.core.storage import StorageManager


class VatesRuntime:
    """Singleton-friendly application container shared across API and CLI."""

    def __init__(self, home: Path | None = None) -> None:
        self.config = ConfigManager(home=home)
        self.storage = StorageManager(self.config)
        self.backends = BackendRegistry(self.config)
        self.downloads = DownloadManager(self.config, on_complete=self._on_download_complete)
        self.rag = LocalRAGEngine(self.storage)
        self.plugins = PluginManager(self.config)
        self._cancel_events: dict[str, asyncio.Event] = {}
        self._hardware_cache: HardwareProfile | None = None

    def get_hardware(self, refresh: bool = False) -> HardwareProfile:
        if refresh or self._hardware_cache is None:
            self._hardware_cache = detect_hardware(self.config.models_dir)
        return self._hardware_cache

    def _on_download_complete(self, job: DownloadJob) -> None:
        """Register a completed model download in the local library."""
        dest = Path(job.dest_path)
        catalog_match = next(
            (m for m in CURATED_CATALOG if m.repo_id == job.repo_id and m.filename == job.filename),
            None,
        )
        mmproj_path: str | None = None
        if job.mmproj_filename:
            cand = dest.parent / job.mmproj_filename
            if cand.exists():
                mmproj_path = str(cand)

        model_id = catalog_match.id if catalog_match else f"{job.repo_id}:{job.filename}"
        model_name = catalog_match.name if catalog_match else dest.stem
        quant = catalog_match.quant if catalog_match else (parse_quantization(job.filename) or "GGUF")
        self.storage.upsert_model(
            {
                "id": model_id,
                "name": model_name,
                "repo_id": job.repo_id,
                "filename": job.filename,
                "path": str(dest),
                "mmproj_path": mmproj_path,
                "size_bytes": dest.stat().st_size if dest.exists() else job.total_bytes,
                "quant": quant,
                "backend": "llamacpp",
                "license": catalog_match.license if catalog_match else None,
                "tasks": catalog_match.tasks if catalog_match else ["chat"],
                "sha256": job.verified_sha256 or job.expected_sha256,
            }
        )

    def get_catalog(
        self,
        task: str | None = None,
        compatibility: str | None = None,
        license_filter: str | None = None,
        max_size_gb: float | None = None,
        sort_by: str = "recommended",
    ) -> list[dict[str, Any]]:
        hw = self.get_hardware()
        installed = self.storage.list_models()
        installed_ids = {m["id"] for m in installed} | {m["filename"] for m in installed}
        entries = evaluate_catalog(
            hardware=hw,
            installed_ids=installed_ids,
            task=task,
            compatibility=compatibility,
            license_filter=license_filter,
            max_size_gb=max_size_gb,
            sort_by=sort_by,  # type: ignore[arg-type]
        )
        return [e.model_dump() for e in entries]

    async def ensure_model_loaded(self, model_id: str | None = None) -> dict[str, Any]:
        """Ensure the requested or default model is loaded in the active backend."""
        target = (
            self.storage.get_model(model_id)
            if model_id
            else (
                self.storage.get_model(self.config.settings.default_model_id)
                if self.config.settings.default_model_id
                else self.storage.get_default_model()
            )
        )
        if not target:
            target = self.storage.get_default_model()
        if not target:
            raise RuntimeError(
                "No local model is installed yet. Install a model from the Catalog or Hugging Face first."
            )

        current = self.backends.current_model()
        if current and current.model_id == target["id"]:
            return target

        await self.backends.load_model(
            model_id=target["id"],
            model_name=target["name"],
            model_path=target["path"],
            hardware=self.get_hardware(),
            preferred_backend=self.config.settings.default_backend
            if self.config.settings.default_backend != "auto"
            else target.get("backend", "auto"),
            mmproj_path=target.get("mmproj_path"),
        )
        return target

    def register_cancel_event(self, stream_key: str) -> asyncio.Event:
        ev = asyncio.Event()
        self._cancel_events[stream_key] = ev
        return ev

    def cancel_stream(self, stream_key: str) -> bool:
        ev = self._cancel_events.get(stream_key)
        if ev:
            ev.set()
            return True
        return False

    def clear_cancel_event(self, stream_key: str) -> None:
        self._cancel_events.pop(stream_key, None)

    def close(self) -> None:
        self.storage.close()
