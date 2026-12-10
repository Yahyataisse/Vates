"""OpenAI-compatible /v1/models and /v1/chat/completions endpoints."""

from __future__ import annotations

import json
import time
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from vates.core.backends.base import ChatMessage, GenerationParams
from vates.core.runtime import VatesRuntime

router = APIRouter(prefix="/v1", tags=["openai-compatible"])


class OpenAIChatMessage(BaseModel):
    role: str
    content: Any


class OpenAIChatCompletionRequest(BaseModel):
    model: str | None = None
    messages: list[OpenAIChatMessage]
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    top_p: float = Field(default=0.9, ge=0.0, le=1.0)
    max_tokens: int = Field(default=1024, ge=1, le=32768)
    stream: bool = False
    stop: list[str] | str | None = None
    seed: int | None = None


def _rt(request: Request) -> VatesRuntime:
    return request.app.state.runtime


def _extract_content_and_images(raw_content: Any) -> tuple[str, list[str]]:
    if isinstance(raw_content, str):
        return raw_content, []
    if isinstance(raw_content, list):
        texts: list[str] = []
        images: list[str] = []
        for part in raw_content:
            if isinstance(part, dict):
                if part.get("type") == "text":
                    texts.append(str(part.get("text", "")))
                elif part.get("type") == "image_url":
                    url = (part.get("image_url") or {}).get("url")
                    if url:
                        images.append(str(url))
        return "\n".join(texts), images
    return str(raw_content), []


@router.get("/models")
async def openai_list_models(request: Request) -> dict:
    rt = _rt(request)
    models = rt.storage.list_models()
    return {
        "object": "list",
        "data": [
            {
                "id": m["id"],
                "object": "model",
                "created": int(m.get("added_at") or time.time()),
                "owned_by": m.get("repo_id", "local"),
                "vates_metadata": {
                    "name": m["name"],
                    "quant": m.get("quant"),
                    "size_bytes": m.get("size_bytes"),
                    "backend": m.get("backend"),
                },
            }
            for m in models
        ],
    }


@router.post("/chat/completions")
async def openai_chat_completions(
    payload: OpenAIChatCompletionRequest, request: Request
) -> Any:
    rt = _rt(request)
    # Match model by exact ID, filename, or name; fallback to default model
    target_id: str | None = None
    if payload.model:
        for m in rt.storage.list_models():
            if payload.model in {m["id"], m["name"], m["filename"]}:
                target_id = m["id"]
                break
        if target_id is None and rt.storage.get_model(payload.model):
            target_id = payload.model

    try:
        loaded_meta = await rt.ensure_model_loaded(target_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    backend = rt.backends.active_backend()
    if backend is None:
        raise HTTPException(status_code=503, detail="No active inference backend.")

    messages: list[ChatMessage] = []
    for m in payload.messages:
        txt, imgs = _extract_content_and_images(m.content)
        role = m.role if m.role in {"system", "user", "assistant", "tool"} else "user"
        messages.append(ChatMessage(role=role, content=txt, images=imgs))  # type: ignore[arg-type]

    stop_list = (
        [payload.stop]
        if isinstance(payload.stop, str)
        else (payload.stop or [])
    )
    params = GenerationParams(
        temperature=payload.temperature,
        top_p=payload.top_p,
        max_tokens=payload.max_tokens,
        seed=payload.seed,
        stop=stop_list,
    )

    completion_id = f"chatcmpl-{uuid.uuid4().hex[:16]}"
    created_ts = int(time.time())
    model_name = loaded_meta["id"]

    if payload.stream:
        async def _openai_stream():
            async for chunk in backend.generate_stream(messages, params):
                if await request.is_disconnected():
                    break
                if chunk.delta:
                    event = {
                        "id": completion_id,
                        "object": "chat.completion.chunk",
                        "created": created_ts,
                        "model": model_name,
                        "choices": [
                            {
                                "index": 0,
                                "delta": {"role": "assistant", "content": chunk.delta},
                                "finish_reason": None,
                            }
                        ],
                    }
                    yield f"data: {json.dumps(event)}\n\n"
                if chunk.done:
                    end_event = {
                        "id": completion_id,
                        "object": "chat.completion.chunk",
                        "created": created_ts,
                        "model": model_name,
                        "choices": [
                            {
                                "index": 0,
                                "delta": {},
                                "finish_reason": chunk.finish_reason or "stop",
                            }
                        ],
                        "usage": {
                            "prompt_tokens": chunk.prompt_tokens,
                            "completion_tokens": chunk.completion_tokens,
                            "total_tokens": chunk.prompt_tokens + chunk.completion_tokens,
                        },
                    }
                    yield f"data: {json.dumps(end_event)}\n\n"
                    yield "data: [DONE]\n\n"

        return StreamingResponse(_openai_stream(), media_type="text/event-stream")

    text_parts: list[str] = []
    prompt_tokens = 0
    completion_tokens = 0
    finish_reason = "stop"
    async for chunk in backend.generate_stream(messages, params):
        if chunk.delta:
            text_parts.append(chunk.delta)
        if chunk.done:
            prompt_tokens = chunk.prompt_tokens
            completion_tokens = chunk.completion_tokens
            finish_reason = chunk.finish_reason or "stop"

    return {
        "id": completion_id,
        "object": "chat.completion",
        "created": created_ts,
        "model": model_name,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": "".join(text_parts)},
                "finish_reason": finish_reason,
            }
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }
