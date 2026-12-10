"""System, hardware, diagnostics, privacy, benchmarks, and settings endpoints."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, HTTPException, Request

from vates import __app_name__, __author__, __license__, __motto__, __version__
from vates.api.schemas import BenchmarkRunRequest, SettingsUpdateRequest
from vates.core.benchmark import run_benchmark
from vates.core.doctor import run_doctor
from vates.core.runtime import VatesRuntime

router = APIRouter(prefix="/api", tags=["system"])


def _rt(request: Request) -> VatesRuntime:
    return request.app.state.runtime


@router.get("/health")
async def health(request: Request) -> dict:
    rt = _rt(request)
    loaded = rt.backends.current_model()
    return {
        "status": "ok",
        "app": __app_name__,
        "version": __version__,
        "loaded_model": loaded.model_dump() if loaded else None,
    }


@router.get("/about")
async def about() -> dict:
    return {
        "name": __app_name__,
        "version": __version__,
        "motto": __motto__,
        "license": __license__,
        "author": __author__,
        "description": (
            "Local-first Roman-inspired AI chat & Hugging Face model runtime "
            "with hardware-aware catalog and OpenAI-compatible API."
        ),
        "repository": "https://github.com/yahyataisse/vates",
    }


@router.get("/hardware")
async def hardware(request: Request, refresh: bool = False) -> dict:
    return _rt(request).get_hardware(refresh=refresh).model_dump()


@router.get("/doctor")
async def doctor(request: Request) -> dict:
    rt = _rt(request)
    return run_doctor(rt.config, rt.backends).model_dump()


@router.get("/backends")
async def backends(request: Request) -> list[dict]:
    rt = _rt(request)
    hw = rt.get_hardware()
    return [s.model_dump() for s in rt.backends.list_statuses(hw)]


@router.get("/privacy")
async def privacy_status(request: Request) -> dict:
    rt = _rt(request)
    s = rt.config.settings
    return {
        "local_only_inference": True,
        "telemetry_enabled": False,
        "bind_host": s.host,
        "is_loopback_only": s.host in {"127.0.0.1", "localhost", "::1"},
        "hf_token_configured": rt.config.get_hf_token() is not None,
        "hf_token_masked": rt.config.masked_hf_token(),
        "web_search_plugin_enabled": s.allow_web_search_plugin,
        "auto_check_updates": s.auto_check_updates,
        "memory_enabled": s.enable_memory,
        "storage_path": str(rt.config.home),
        "network_scope": (
            "Zero outbound requests during inference. Network is used only when you explicitly "
            "search or download models from Hugging Face."
        ),
    }


@router.get("/settings")
async def get_settings(request: Request) -> dict:
    rt = _rt(request)
    data = rt.config.settings.model_dump()
    data["hf_token_masked"] = rt.config.masked_hf_token()
    data["hf_token_configured"] = rt.config.get_hf_token() is not None
    return data


@router.patch("/settings")
async def update_settings(payload: SettingsUpdateRequest, request: Request) -> dict:
    rt = _rt(request)
    if payload.clear_hf_token:
        rt.config.set_hf_token(None)
    elif payload.hf_token is not None:
        rt.config.set_hf_token(payload.hf_token)

    updates = payload.model_dump(
        exclude={"hf_token", "clear_hf_token"}, exclude_none=True
    )
    updated = rt.config.update_settings(updates)
    data = updated.model_dump()
    data["hf_token_masked"] = rt.config.masked_hf_token()
    data["hf_token_configured"] = rt.config.get_hf_token() is not None
    return data


@router.get("/benchmarks")
async def list_benchmarks(request: Request) -> list[dict]:
    return _rt(request).storage.list_benchmarks()


@router.post("/benchmarks/run")
async def trigger_benchmark(payload: BenchmarkRunRequest, request: Request) -> dict:
    rt = _rt(request)
    try:
        return await run_benchmark(
            model_id=payload.model_id,
            storage=rt.storage,
            backends=rt.backends,
            hardware=rt.get_hardware(),
            max_tokens=payload.max_tokens,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/updates/check")
async def check_updates(request: Request) -> dict:
    rt = _rt(request)
    # Opt-in only; returns local version info without network unless auto_check_updates or explicit call
    latest = __version__
    status = "up_to_date"
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.get(
                "https://api.github.com/repos/yahyataisse/vates/releases/latest",
                headers={"User-Agent": "Vates/0.1.0"},
            )
            if resp.status_code == 200:
                tag = (resp.json().get("tag_name") or "").lstrip("v")
                if tag and tag != __version__:
                    latest = tag
                    status = "update_available"
    except Exception:
        status = "offline"
    return {
        "current_version": __version__,
        "latest_version": latest,
        "status": status,
        "auto_check_updates": rt.config.settings.auto_check_updates,
    }
