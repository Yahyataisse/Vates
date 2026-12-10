"""Hugging Face Hub live search, repository inspection, and GGUF quantization discovery."""

from __future__ import annotations

import re
from typing import Any

import httpx
from pydantic import BaseModel, Field

HF_API_BASE = "https://huggingface.co/api"
HF_WEB_BASE = "https://huggingface.co"

QUANT_PATTERN = re.compile(
    r"(IQ[1-4]_[A-Z]+|Q[2-8]_[0-9A-Za-z_]+|F16|BF16|F32)", re.IGNORECASE
)


class HFRepoFile(BaseModel):
    """A downloadable file inside a Hugging Face repository."""

    filename: str
    size_bytes: int = 0
    quant: str | None = None
    is_gguf: bool = False
    is_mmproj: bool = False
    sha256: str | None = None
    download_url: str


class HFSearchResult(BaseModel):
    """Summary of a Hugging Face model returned by live search."""

    repo_id: str
    author: str | None = None
    downloads: int = 0
    likes: int = 0
    gated: bool = False
    private: bool = False
    tags: list[str] = Field(default_factory=list)
    license: str | None = None
    pipeline_tag: str | None = None
    has_gguf: bool = False


class HFRepoInspection(BaseModel):
    """Detailed inspection result for a user-supplied or catalog Hugging Face repo."""

    repo_id: str
    exists: bool = True
    gated: bool = False
    private: bool = False
    requires_auth: bool = False
    license: str | None = None
    pipeline_tag: str | None = None
    downloads: int = 0
    likes: int = 0
    tags: list[str] = Field(default_factory=list)
    gguf_files: list[HFRepoFile] = Field(default_factory=list)
    other_files: list[HFRepoFile] = Field(default_factory=list)
    suggested_gguf_repos: list[HFSearchResult] = Field(default_factory=list)
    error: str | None = None


def parse_quantization(filename: str) -> str | None:
    """Extract GGUF quantization tag (e.g. Q4_K_M, Q8_0, IQ4_XS) from filename."""
    match = QUANT_PATTERN.search(filename)
    return match.group(1).upper() if match else None


def validate_repo_id(repo_id: str) -> str:
    """Normalize and validate a Hugging Face repository ID (owner/name)."""
    cleaned = repo_id.strip()
    if cleaned.startswith("https://huggingface.co/"):
        cleaned = cleaned[len("https://huggingface.co/") :]
    cleaned = cleaned.strip("/")
    if not re.match(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$", cleaned):
        raise ValueError(
            f"Invalid Hugging Face repo ID '{repo_id}'. Expected format: 'owner/model-name' (e.g. Qwen/Qwen3-8B)."
        )
    return cleaned


def _extract_license(tags: list[str], card_data: dict[str, Any] | None) -> str | None:
    for tag in tags:
        if tag.startswith("license:"):
            return tag.split(":", 1)[1]
    if isinstance(card_data, dict):
        lic = card_data.get("license")
        if isinstance(lic, str):
            return lic
        if isinstance(lic, list) and lic:
            return str(lic[0])
    return None


def _auth_headers(token: str | None) -> dict[str, str]:
    headers = {"User-Agent": "Vates/0.1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


async def search_models(
    query: str,
    limit: int = 20,
    gguf_only: bool = True,
    token: str | None = None,
) -> list[HFSearchResult]:
    """Search Hugging Face Hub live for models matching query."""
    params: dict[str, Any] = {
        "search": query.strip(),
        "limit": min(max(limit, 1), 50),
        "sort": "downloads",
        "direction": "-1",
        "full": "true",
    }
    if gguf_only:
        params["filter"] = "gguf"

    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        resp = await client.get(
            f"{HF_API_BASE}/models", params=params, headers=_auth_headers(token)
        )
        resp.raise_for_status()
        items = resp.json()

    results: list[HFSearchResult] = []
    for item in items:
        repo_id = item.get("id") or item.get("modelId")
        if not repo_id:
            continue
        tags = item.get("tags") or []
        gated_val = item.get("gated", False)
        results.append(
            HFSearchResult(
                repo_id=repo_id,
                author=repo_id.split("/", 1)[0] if "/" in repo_id else None,
                downloads=int(item.get("downloads") or 0),
                likes=int(item.get("likes") or 0),
                gated=bool(gated_val),
                private=bool(item.get("private", False)),
                tags=tags[:12],
                license=_extract_license(tags, item.get("cardData")),
                pipeline_tag=item.get("pipeline_tag"),
                has_gguf="gguf" in tags or "gguf" in repo_id.lower(),
            )
        )
    return results


async def inspect_repo(
    repo_id: str,
    token: str | None = None,
) -> HFRepoInspection:
    """Inspect a Hugging Face repo, list GGUF quantizations, and suggest GGUF siblings if needed."""
    normalized = validate_repo_id(repo_id)
    url = f"{HF_API_BASE}/models/{normalized}?blobs=true"

    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        resp = await client.get(url, headers=_auth_headers(token))
        if resp.status_code == 404:
            return HFRepoInspection(
                repo_id=normalized,
                exists=False,
                error=f"Repository '{normalized}' was not found on Hugging Face.",
            )
        if resp.status_code in {401, 403}:
            return HFRepoInspection(
                repo_id=normalized,
                exists=True,
                gated=True,
                requires_auth=True,
                error=(
                    f"Repository '{normalized}' is gated or private. "
                    "Add a Hugging Face access token in Settings and accept the model license on huggingface.co."
                ),
            )
        resp.raise_for_status()
        data = resp.json()

    tags = data.get("tags") or []
    gated_val = bool(data.get("gated", False))
    siblings = data.get("siblings") or []
    gguf_files: list[HFRepoFile] = []
    other_files: list[HFRepoFile] = []

    for sib in siblings:
        fname = sib.get("rfilename")
        if not fname:
            continue
        size_bytes = int(sib.get("size") or (sib.get("lfs") or {}).get("size") or 0)
        sha256 = (sib.get("lfs") or {}).get("sha256")
        download_url = f"{HF_WEB_BASE}/{normalized}/resolve/main/{fname}"
        is_gguf = fname.lower().endswith(".gguf")
        is_mmproj = "mmproj" in fname.lower()
        file_obj = HFRepoFile(
            filename=fname,
            size_bytes=size_bytes,
            quant=parse_quantization(fname) if is_gguf and not is_mmproj else None,
            is_gguf=is_gguf,
            is_mmproj=is_mmproj,
            sha256=sha256,
            download_url=download_url,
        )
        if is_gguf:
            gguf_files.append(file_obj)
        elif fname.endswith((".safetensors", ".json")):
            other_files.append(file_obj)

    # Sort GGUFs so Q4_K_M / Q4_K_S / Q8_0 appear prominently
    def _gguf_sort_key(f: HFRepoFile) -> tuple[int, int, str]:
        if f.is_mmproj:
            return (2, f.size_bytes, f.filename)
        q = (f.quant or "").upper()
        priority = 0 if q == "Q4_K_M" else (1 if "Q4" in q or "Q5" in q or q == "Q8_0" else 3)
        return (priority, f.size_bytes, f.filename)

    gguf_files.sort(key=_gguf_sort_key)

    suggested_gguf: list[HFSearchResult] = []
    if not gguf_files:
        # e.g. user entered "Qwen/Qwen3-8B" — automatically find matching GGUF conversions
        model_stem = normalized.split("/", 1)[-1]
        try:
            suggested_gguf = await search_models(
                f"{model_stem} GGUF", limit=6, gguf_only=True, token=token
            )
        except Exception:
            suggested_gguf = []

    return HFRepoInspection(
        repo_id=normalized,
        exists=True,
        gated=gated_val,
        private=bool(data.get("private", False)),
        requires_auth=False,
        license=_extract_license(tags, data.get("cardData")),
        pipeline_tag=data.get("pipeline_tag"),
        downloads=int(data.get("downloads") or 0),
        likes=int(data.get("likes") or 0),
        tags=tags[:15],
        gguf_files=gguf_files,
        other_files=other_files[:30],
        suggested_gguf_repos=suggested_gguf,
    )
