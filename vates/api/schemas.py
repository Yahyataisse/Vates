"""FastAPI request and response schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from vates.core.backends.base import GenerationParams


class SettingsUpdateRequest(BaseModel):
    models_dir: str | None = None
    host: str | None = None
    port: int | None = Field(default=None, ge=1, le=65535)
    default_backend: Literal["auto", "llamacpp", "ollama", "transformers"] | None = None
    default_model_id: str | None = None
    context_length: int | None = Field(default=None, ge=512, le=131072)
    gpu_layers: int | None = Field(default=None, ge=-1, le=512)
    threads: int | None = Field(default=None, ge=0, le=256)
    theme: Literal["dark", "light"] | None = None
    language: Literal["en", "ar"] | None = None
    ollama_url: str | None = None
    allow_web_search_plugin: bool | None = None
    auto_check_updates: bool | None = None
    enable_memory: bool | None = None
    onboarding_completed: bool | None = None
    hf_token: str | None = None
    clear_hf_token: bool = False


class HFInspectRequest(BaseModel):
    repo_id: str


class DownloadRequest(BaseModel):
    repo_id: str
    filename: str
    total_bytes: int = 0
    expected_sha256: str | None = None
    mmproj_filename: str | None = None


class ModelActionRequest(BaseModel):
    model_id: str


class ImportLocalModelRequest(BaseModel):
    path: str
    copy_to_library: bool = False


class BenchmarkRunRequest(BaseModel):
    model_id: str
    max_tokens: int = Field(default=96, ge=16, le=512)


class ConversationCreateRequest(BaseModel):
    title: str = "New Dialogue"
    model_id: str | None = None
    system_prompt: str = ""
    params: dict[str, Any] = Field(default_factory=dict)


class ConversationUpdateRequest(BaseModel):
    title: str | None = None
    model_id: str | None = None
    system_prompt: str | None = None
    pinned: bool | None = None
    params: dict[str, Any] | None = None


class BranchRequest(BaseModel):
    up_to_message_id: str | None = None


class MessageEditRequest(BaseModel):
    content: str


class ChatStreamRequest(BaseModel):
    conversation_id: str
    message: str = ""
    images: list[str] = Field(default_factory=list)
    model_id: str | None = None
    system_prompt: str | None = None
    params: GenerationParams = Field(default_factory=GenerationParams)
    rag_doc_ids: list[str] = Field(default_factory=list)
    use_rag: bool = False
    use_memory: bool = True
    regenerate: bool = False
    edit_message_id: str | None = None


class ChatStopRequest(BaseModel):
    stream_id: str


class CompareRequest(BaseModel):
    prompt: str
    model_a_id: str
    model_b_id: str
    system_prompt: str = "You are a helpful, concise assistant."
    params: GenerationParams = Field(default_factory=GenerationParams)


class PresetCreateRequest(BaseModel):
    id: str | None = None
    name: str
    category: str = "custom"
    system_prompt: str = ""
    user_template: str = ""
    is_system_persona: bool = True


class PresetImportRequest(BaseModel):
    presets: list[PresetCreateRequest]


class MemoryCreateRequest(BaseModel):
    content: str
    source: str = "manual"


class MemoryToggleRequest(BaseModel):
    enabled: bool


class PluginRunRequest(BaseModel):
    name: str
    argument: str


class RAGSearchRequest(BaseModel):
    query: str
    doc_ids: list[str] | None = None
    top_k: int = Field(default=4, ge=1, le=20)
