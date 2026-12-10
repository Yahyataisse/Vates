"""Catalog, Hugging Face Hub, download queue, and installed model library routes."""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from vates.api.schemas import (
    DownloadRequest,
    HFInspectRequest,
    ImportLocalModelRequest,
    ModelActionRequest,
)
from vates.core.huggingface import inspect_repo, search_models
from vates.core.runtime import VatesRuntime

router = APIRouter(prefix="/api", tags=["models"])


def _rt(request: Request) -> VatesRuntime:
    return request.app.state.runtime


@router.get("/catalog")
async def get_catalog(
    request: Request,
    task: str | None = None,
    compatibility: str | None = None,
    license: str | None = None,
    max_size_gb: float | None = None,
    sort_by: str = "recommended",
) -> list[dict]:
    return _rt(request).get_catalog(
        task=task,
        compatibility=compatibility,
        license_filter=license,
        max_size_gb=max_size_gb,
        sort_by=sort_by,
    )


@router.get("/hf/search")
async def hf_search(
    request: Request,
    q: str,
    gguf_only: bool = True,
    limit: int = 20,
) -> list[dict]:
    if not q.strip():
        return []
    rt = _rt(request)
    try:
        results = await search_models(
            query=q, limit=limit, gguf_only=gguf_only, token=rt.config.get_hf_token()
        )
        return [r.model_dump() for r in results]
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Hugging Face search failed: {exc}") from exc


@router.post("/hf/inspect")
async def hf_inspect(payload: HFInspectRequest, request: Request) -> dict:
    rt = _rt(request)
    try:
        inspection = await inspect_repo(payload.repo_id, token=rt.config.get_hf_token())
        return inspection.model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Hugging Face inspection failed: {exc}") from exc


@router.get("/downloads")
async def list_downloads(request: Request) -> list[dict]:
    return [j.model_dump() for j in _rt(request).downloads.list_jobs()]


@router.get("/downloads/stream")
async def stream_downloads(request: Request) -> StreamingResponse:
    rt = _rt(request)

    async def _gen():
        async for event in rt.downloads.subscribe():
            if await request.is_disconnected():
                break
            yield f"data: {json.dumps(event)}\n\n"
            await asyncio.sleep(0)

    return StreamingResponse(_gen(), media_type="text/event-stream")


@router.post("/downloads")
async def start_download(payload: DownloadRequest, request: Request) -> dict:
    rt = _rt(request)
    try:
        job = await rt.downloads.enqueue(
            repo_id=payload.repo_id,
            filename=payload.filename,
            total_bytes=payload.total_bytes,
            expected_sha256=payload.expected_sha256,
            mmproj_filename=payload.mmproj_filename,
        )
        return job.model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/downloads/{job_id}/pause")
async def pause_download(job_id: str, request: Request) -> dict:
    try:
        return (await _rt(request).downloads.pause(job_id)).model_dump()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/downloads/{job_id}/resume")
async def resume_download(job_id: str, request: Request) -> dict:
    try:
        return (await _rt(request).downloads.resume(job_id)).model_dump()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/downloads/{job_id}/cancel")
async def cancel_download(job_id: str, request: Request) -> dict:
    try:
        return (await _rt(request).downloads.cancel(job_id)).model_dump()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/models")
async def list_installed_models(request: Request) -> dict:
    rt = _rt(request)
    models = rt.storage.list_models()
    loaded = rt.backends.current_model()
    total_bytes = sum(int(m.get("size_bytes", 0)) for m in models)
    return {
        "models": models,
        "loaded_model": loaded.model_dump() if loaded else None,
        "total_size_bytes": total_bytes,
        "models_dir": str(rt.config.models_dir),
    }


@router.post("/models/import")
async def import_local_model(payload: ImportLocalModelRequest, request: Request) -> dict:
    rt = _rt(request)
    try:
        meta = rt.downloads.import_local_gguf(payload.path, copy_to_library=payload.copy_to_library)
        return rt.storage.upsert_model(meta)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/models/load")
async def load_model(payload: ModelActionRequest, request: Request) -> dict:
    rt = _rt(request)
    try:
        await rt.ensure_model_loaded(payload.model_id)
        loaded = rt.backends.current_model()
        return {"status": "loaded", "loaded_model": loaded.model_dump() if loaded else None}
    except RuntimeError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/models/unload")
async def unload_model(request: Request) -> dict:
    await _rt(request).backends.unload()
    return {"status": "unloaded"}


@router.post("/models/default")
async def set_default_model(payload: ModelActionRequest, request: Request) -> dict:
    try:
        return _rt(request).storage.set_default_model(payload.model_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/models/delete")
async def delete_model(payload: ModelActionRequest, request: Request) -> dict:
    rt = _rt(request)
    loaded = rt.backends.current_model()
    if loaded and loaded.model_id == payload.model_id:
        await rt.backends.unload()
    deleted = rt.storage.delete_model(payload.model_id, delete_file=True)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Model '{payload.model_id}' not found.")
    return {"status": "deleted", "model_id": payload.model_id}
