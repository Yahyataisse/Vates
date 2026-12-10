"""Conversations, streaming chat, compare mode, RAG, presets, memory, and plugin endpoints."""

from __future__ import annotations

import json
import uuid
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import PlainTextResponse, StreamingResponse

from vates.api.schemas import (
    BranchRequest,
    ChatStopRequest,
    ChatStreamRequest,
    CompareRequest,
    ConversationCreateRequest,
    ConversationUpdateRequest,
    MemoryCreateRequest,
    MemoryToggleRequest,
    MessageEditRequest,
    PluginRunRequest,
    PresetCreateRequest,
    PresetImportRequest,
    RAGSearchRequest,
)
from vates.core.backends.base import ChatMessage
from vates.core.runtime import VatesRuntime

router = APIRouter(prefix="/api", tags=["chat"])


def _rt(request: Request) -> VatesRuntime:
    return request.app.state.runtime


@router.get("/conversations")
async def list_conversations(request: Request, q: str | None = None) -> list[dict]:
    return _rt(request).storage.list_conversations(search=q)


@router.post("/conversations")
async def create_conversation(payload: ConversationCreateRequest, request: Request) -> dict:
    rt = _rt(request)
    model_id = payload.model_id
    if not model_id:
        default_m = rt.storage.get_default_model()
        model_id = default_m["id"] if default_m else None
    return rt.storage.create_conversation(
        title=payload.title,
        model_id=model_id,
        system_prompt=payload.system_prompt,
        params=payload.params,
    )


@router.get("/conversations/{conv_id}")
async def get_conversation(conv_id: str, request: Request) -> dict:
    conv = _rt(request).storage.get_conversation(conv_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conv


@router.patch("/conversations/{conv_id}")
async def update_conversation(
    conv_id: str, payload: ConversationUpdateRequest, request: Request
) -> dict:
    try:
        return _rt(request).storage.update_conversation(
            conv_id, payload.model_dump(exclude_none=True)
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/conversations/{conv_id}")
async def delete_conversation(conv_id: str, request: Request) -> dict:
    ok = _rt(request).storage.delete_conversation(conv_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"status": "deleted"}


@router.post("/conversations/{conv_id}/branch")
async def branch_conversation(
    conv_id: str, payload: BranchRequest, request: Request
) -> dict:
    try:
        return _rt(request).storage.branch_conversation(
            conv_id, up_to_message_id=payload.up_to_message_id
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/conversations/{conv_id}/export")
async def export_conversation(conv_id: str, request: Request, fmt: str = "markdown") -> PlainTextResponse:
    try:
        content = _rt(request).storage.export_conversation(conv_id, fmt=fmt)
        media = "application/json" if fmt == "json" else "text/markdown"
        return PlainTextResponse(content, media_type=media)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/messages/{message_id}")
async def edit_message(
    message_id: str, payload: MessageEditRequest, request: Request
) -> dict:
    try:
        return _rt(request).storage.update_message(message_id, payload.content)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/chat/stop")
async def stop_chat(payload: ChatStopRequest, request: Request) -> dict:
    stopped = _rt(request).cancel_stream(payload.stream_id)
    return {"stopped": stopped}


@router.post("/chat/stream")
async def stream_chat(payload: ChatStreamRequest, request: Request) -> StreamingResponse:
    rt = _rt(request)
    conv = rt.storage.get_conversation(payload.conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    if payload.edit_message_id:
        rt.storage.update_message(payload.edit_message_id, payload.message)
        rt.storage.delete_messages_after(
            payload.conversation_id, payload.edit_message_id, inclusive=False
        )
    elif payload.regenerate:
        msgs = conv.get("messages", [])
        if msgs and msgs[-1]["role"] == "assistant":
            rt.storage.delete_messages_after(
                payload.conversation_id, msgs[-1]["id"], inclusive=True
            )
    else:
        if not payload.message.strip() and not payload.images:
            raise HTTPException(status_code=400, detail="Message cannot be empty.")
        rt.storage.add_message(
            conversation_id=payload.conversation_id,
            role="user",
            content=payload.message,
            images=payload.images,
        )
        # Auto-title new conversations from first prompt
        if conv["title"] == "New Dialogue" and payload.message.strip():
            short_title = payload.message.strip().splitlines()[0][:48]
            rt.storage.update_conversation(payload.conversation_id, {"title": short_title})

    # Refresh conversation history
    conv = rt.storage.get_conversation(payload.conversation_id)
    assert conv is not None
    target_model_id = payload.model_id or conv.get("model_id")
    if payload.model_id and payload.model_id != conv.get("model_id"):
        rt.storage.update_conversation(payload.conversation_id, {"model_id": payload.model_id})

    stream_id = uuid.uuid4().hex[:12]
    cancel_ev = rt.register_cancel_event(stream_id)

    async def _sse_generator():
        citations: list[dict] = []
        try:
            yield f"data: {json.dumps({'type': 'meta', 'stream_id': stream_id})}\n\n"
            loaded_meta = await rt.ensure_model_loaded(target_model_id)
            backend = rt.backends.active_backend()
            if backend is None:
                raise RuntimeError("No active inference backend available.")

            # Build system prompt with optional memory & RAG citations
            sys_parts: list[str] = []
            base_sys = (
                payload.system_prompt
                if payload.system_prompt is not None
                else (conv.get("system_prompt") or "You are Vates, a helpful, concise local AI assistant.")
            )
            if base_sys.strip():
                sys_parts.append(base_sys.strip())

            if payload.use_memory and rt.config.settings.enable_memory:
                facts = rt.storage.list_memory_facts(only_enabled=True)
                if facts:
                    mem_lines = "\n".join(f"- {f['content']}" for f in facts[:15])
                    sys_parts.append(f"User Memory Facts:\n{mem_lines}")

            history = conv.get("messages", [])
            last_user_text = next(
                (m["content"] for m in reversed(history) if m["role"] == "user"), ""
            )
            if payload.use_rag and last_user_text:
                citations = rt.rag.retrieve(
                    last_user_text, doc_ids=payload.rag_doc_ids or None, top_k=4
                )
                if citations:
                    ctx_blocks = "\n\n".join(
                        f"[{i + 1}] ({c['filename']} #{c['chunk_index']}): {c['excerpt']}"
                        for i, c in enumerate(citations)
                    )
                    sys_parts.append(
                        "Use the following local document excerpts to answer accurately and cite them as [1], [2], etc.:\n"
                        + ctx_blocks
                    )

            chat_messages: list[ChatMessage] = []
            if sys_parts:
                chat_messages.append(ChatMessage(role="system", content="\n\n".join(sys_parts)))
            for m in history:
                chat_messages.append(
                    ChatMessage(role=m["role"], content=m["content"], images=m.get("images", []))
                )

            if citations:
                yield f"data: {json.dumps({'type': 'citations', 'citations': citations})}\n\n"

            full_text: list[str] = []
            final_stats: dict = {}
            async for chunk in backend.generate_stream(
                chat_messages, payload.params, cancel_event=cancel_ev
            ):
                if await request.is_disconnected():
                    cancel_ev.set()
                    break
                if chunk.delta:
                    full_text.append(chunk.delta)
                    yield f"data: {json.dumps({'type': 'token', 'delta': chunk.delta, 'tokens': chunk.completion_tokens, 'tps': chunk.tokens_per_second})}\n\n"
                if chunk.done:
                    final_stats = {
                        "prompt_tokens": chunk.prompt_tokens,
                        "completion_tokens": chunk.completion_tokens,
                        "tokens_per_second": chunk.tokens_per_second,
                        "ttft_ms": chunk.ttft_ms,
                        "finish_reason": chunk.finish_reason,
                        "model_id": loaded_meta["id"],
                        "model_name": loaded_meta["name"],
                        "citations": citations,
                    }

            assistant_text = "".join(full_text)
            if assistant_text:
                saved_msg = rt.storage.add_message(
                    conversation_id=payload.conversation_id,
                    role="assistant",
                    content=assistant_text,
                    model_id=loaded_meta["id"],
                    stats=final_stats,
                )
                yield f"data: {json.dumps({'type': 'done', 'message': saved_msg, 'stats': final_stats})}\n\n"
            else:
                yield f"data: {json.dumps({'type': 'done', 'message': None, 'stats': final_stats})}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'error': str(exc)})}\n\n"
        finally:
            rt.clear_cancel_event(stream_id)

    return StreamingResponse(_sse_generator(), media_type="text/event-stream")


@router.post("/chat/compare")
async def compare_models(payload: CompareRequest, request: Request) -> dict:
    """Run one prompt sequentially across two installed models and return side-by-side outputs."""
    rt = _rt(request)
    results = []
    messages = [
        ChatMessage(role="system", content=payload.system_prompt),
        ChatMessage(role="user", content=payload.prompt),
    ]
    for model_id in (payload.model_a_id, payload.model_b_id):
        try:
            meta = await rt.ensure_model_loaded(model_id)
            backend = rt.backends.active_backend()
            assert backend is not None
            chunks: list[str] = []
            stats: dict = {}
            async for chunk in backend.generate_stream(messages, payload.params):
                if chunk.delta:
                    chunks.append(chunk.delta)
                if chunk.done:
                    stats = {
                        "completion_tokens": chunk.completion_tokens,
                        "tokens_per_second": chunk.tokens_per_second,
                        "ttft_ms": chunk.ttft_ms,
                    }
            results.append(
                {
                    "model_id": meta["id"],
                    "model_name": meta["name"],
                    "output": "".join(chunks),
                    "stats": stats,
                }
            )
        except Exception as exc:
            results.append({"model_id": model_id, "error": str(exc), "output": ""})
    return {"results": results}


# --- Presets & Prompt Library ---


@router.get("/presets")
async def list_presets(request: Request) -> list[dict]:
    return _rt(request).storage.list_presets()


@router.post("/presets")
async def save_preset(payload: PresetCreateRequest, request: Request) -> dict:
    return _rt(request).storage.save_preset(payload.model_dump())


@router.post("/presets/import")
async def import_presets(payload: PresetImportRequest, request: Request) -> list[dict]:
    rt = _rt(request)
    return [rt.storage.save_preset(p.model_dump()) for p in payload.presets]


@router.delete("/presets/{preset_id}")
async def delete_preset(preset_id: str, request: Request) -> dict:
    ok = _rt(request).storage.delete_preset(preset_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Custom preset not found.")
    return {"status": "deleted"}


# --- RAG Documents ---


@router.get("/rag/documents")
async def list_rag_docs(request: Request) -> list[dict]:
    return _rt(request).storage.list_rag_documents()


@router.post("/rag/documents")
async def upload_rag_doc(request: Request, file: Annotated[UploadFile, File()]) -> dict:
    rt = _rt(request)
    content = await file.read()
    if len(content) > 25 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Document exceeds 25 MB limit.")
    try:
        return rt.rag.ingest_bytes(file.filename or "document.txt", content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/rag/documents/{doc_id}")
async def delete_rag_doc(doc_id: str, request: Request) -> dict:
    ok = _rt(request).storage.delete_rag_document(doc_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Document not found.")
    return {"status": "deleted"}


@router.post("/rag/search")
async def search_rag(payload: RAGSearchRequest, request: Request) -> list[dict]:
    return _rt(request).rag.retrieve(
        payload.query, doc_ids=payload.doc_ids, top_k=payload.top_k
    )


# --- Memory ---


@router.get("/memory")
async def list_memory(request: Request) -> list[dict]:
    return _rt(request).storage.list_memory_facts()


@router.post("/memory")
async def add_memory(payload: MemoryCreateRequest, request: Request) -> dict:
    if not payload.content.strip():
        raise HTTPException(status_code=400, detail="Memory content cannot be empty.")
    return _rt(request).storage.add_memory_fact(payload.content, source=payload.source)


@router.patch("/memory/{fact_id}")
async def toggle_memory(
    fact_id: str, payload: MemoryToggleRequest, request: Request
) -> dict:
    try:
        return _rt(request).storage.toggle_memory_fact(fact_id, payload.enabled)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/memory/{fact_id}")
async def delete_memory(fact_id: str, request: Request) -> dict:
    ok = _rt(request).storage.delete_memory_fact(fact_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Memory fact not found.")
    return {"status": "deleted"}


# --- Plugins ---


@router.get("/plugins")
async def list_plugins(request: Request) -> list[dict]:
    return _rt(request).plugins.list_plugins()


@router.post("/plugins/run")
async def run_plugin(payload: PluginRunRequest, request: Request) -> dict:
    rt = _rt(request)
    try:
        output = rt.plugins.run(payload.name, payload.argument)
        return {"name": payload.name, "output": output}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
