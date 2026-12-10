"""Curated Hugging Face open-source model catalog and hardware compatibility estimator."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from vates.core.hardware import HardwareProfile

CompatibilityStatus = Literal["runs_great", "runs_slowly", "too_large"]
ModelTask = Literal["chat", "coding", "reasoning", "vision"]


class CatalogModel(BaseModel):
    """Curated open-source GGUF model verified against Hugging Face Hub."""

    id: str
    name: str
    family: str
    repo_id: str
    filename: str
    mmproj_filename: str | None = None
    params_b: float
    quant: str
    size_bytes: int
    context_length: int = 8192
    tasks: list[ModelTask] = Field(default_factory=lambda: ["chat"])
    license: str
    gated: bool = False
    description: str
    tags: list[str] = Field(default_factory=list)


class CompatibilityResult(BaseModel):
    """Estimated resource footprint and hardware fit for a model."""

    status: CompatibilityStatus
    label: str
    required_ram_gb: float
    recommended_vram_gb: float
    estimated_offload: Literal["full_gpu", "partial_gpu", "cpu_only"]
    reason: str


class CatalogEntryWithFit(BaseModel):
    """Catalog model paired with live compatibility assessment for current hardware."""

    model: CatalogModel
    compatibility: CompatibilityResult
    installed: bool = False
    recommended: bool = False


def estimate_compatibility(
    size_bytes: int,
    hardware: HardwareProfile,
    context_length: int = 4096,
    params_b: float | None = None,
) -> CompatibilityResult:
    """Estimate memory requirement and classify fit as runs_great / runs_slowly / too_large."""
    file_gb = max(0.2, size_bytes / (1024**3))
    # KV cache + compute buffer overhead scales with context and parameter count
    kv_overhead_gb = max(0.35, min(2.5, (context_length / 4096) * 0.45 + (params_b or file_gb * 1.6) * 0.06))
    required_ram_gb = round(file_gb + kv_overhead_gb, 2)
    recommended_vram_gb = round(file_gb + kv_overhead_gb * 0.85, 2)

    avail_ram = hardware.ram_available_gb
    total_ram = hardware.ram_total_gb
    vram = hardware.total_vram_gb

    if vram >= recommended_vram_gb and hardware.best_accelerator in {"cuda", "rocm", "metal"}:
        return CompatibilityResult(
            status="runs_great",
            label="Runs great",
            required_ram_gb=required_ram_gb,
            recommended_vram_gb=recommended_vram_gb,
            estimated_offload="full_gpu",
            reason=f"Fits in {vram:.1f} GB VRAM ({hardware.best_accelerator.upper()}) with full GPU offload.",
        )

    if vram >= required_ram_gb * 0.45 and total_ram >= required_ram_gb * 1.15 and hardware.best_accelerator != "cpu":
        return CompatibilityResult(
            status="runs_slowly",
            label="Runs slowly",
            required_ram_gb=required_ram_gb,
            recommended_vram_gb=recommended_vram_gb,
            estimated_offload="partial_gpu",
            reason=f"Partial GPU offload ({vram:.1f} GB VRAM + system RAM); expect moderate speed.",
        )

    if total_ram >= required_ram_gb * 1.35 and avail_ram >= required_ram_gb * 0.85:
        if file_gb <= 2.8 and hardware.cpu_cores_physical >= 4:
            return CompatibilityResult(
                status="runs_great",
                label="Runs great",
                required_ram_gb=required_ram_gb,
                recommended_vram_gb=recommended_vram_gb,
                estimated_offload="cpu_only",
                reason=f"Lightweight ({file_gb:.1f} GB) model fits cleanly in {total_ram:.1f} GB RAM on {hardware.cpu_cores_physical} CPU cores.",
            )
        return CompatibilityResult(
            status="runs_slowly",
            label="Runs slowly",
            required_ram_gb=required_ram_gb,
            recommended_vram_gb=recommended_vram_gb,
            estimated_offload="cpu_only",
            reason=f"Fits in {total_ram:.1f} GB system RAM, running on CPU without full GPU offload.",
        )

    if total_ram >= required_ram_gb * 1.05:
        return CompatibilityResult(
            status="runs_slowly",
            label="Runs slowly",
            required_ram_gb=required_ram_gb,
            recommended_vram_gb=recommended_vram_gb,
            estimated_offload="cpu_only",
            reason=f"Tight memory headroom ({avail_ram:.1f} GB free / {total_ram:.1f} GB total).",
        )

    return CompatibilityResult(
        status="too_large",
        label="Too large for this device",
        required_ram_gb=required_ram_gb,
        recommended_vram_gb=recommended_vram_gb,
        estimated_offload="cpu_only",
        reason=f"Needs ~{required_ram_gb:.1f} GB memory; device has {total_ram:.1f} GB RAM / {vram:.1f} GB VRAM.",
    )


# All repo IDs, filenames, byte sizes, and licenses below were verified against https://huggingface.co/api/models
CURATED_CATALOG: list[CatalogModel] = [
    CatalogModel(
        id="unsloth/Qwen3-0.6B-GGUF:Q4_K_M",
        name="Qwen 3 0.6B (Q4_K_M)",
        family="Qwen",
        repo_id="unsloth/Qwen3-0.6B-GGUF",
        filename="Qwen3-0.6B-Q4_K_M.gguf",
        params_b=0.6,
        quant="Q4_K_M",
        size_bytes=396_705_472,
        context_length=32768,
        tasks=["chat", "reasoning"],
        license="apache-2.0",
        description="Ultra-compact Qwen 3 model with thinking mode support; ideal for instant local testing and edge devices.",
        tags=["fast", "tiny", "multilingual", "thinking"],
    ),
    CatalogModel(
        id="Qwen/Qwen2.5-0.5B-Instruct-GGUF:Q4_K_M",
        name="Qwen 2.5 0.5B Instruct (Q4_K_M)",
        family="Qwen",
        repo_id="Qwen/Qwen2.5-0.5B-Instruct-GGUF",
        filename="qwen2.5-0.5b-instruct-q4_k_m.gguf",
        params_b=0.5,
        quant="Q4_K_M",
        size_bytes=491_400_032,
        context_length=32768,
        tasks=["chat"],
        license="apache-2.0",
        description="Featherweight Qwen 2.5 instruct model that runs smoothly on virtually any CPU or laptop.",
        tags=["fast", "tiny", "multilingual"],
    ),
    CatalogModel(
        id="unsloth/gemma-3-1b-it-GGUF:Q4_K_M",
        name="Gemma 3 1B IT (Q4_K_M)",
        family="Gemma",
        repo_id="unsloth/gemma-3-1b-it-GGUF",
        filename="gemma-3-1b-it-Q4_K_M.gguf",
        params_b=1.0,
        quant="Q4_K_M",
        size_bytes=806_058_272,
        context_length=32768,
        tasks=["chat"],
        license="gemma",
        description="Google's compact Gemma 3 instruction-tuned model balancing speed and crisp prose.",
        tags=["google", "compact", "fast"],
    ),
    CatalogModel(
        id="bartowski/Llama-3.2-1B-Instruct-GGUF:Q4_K_M",
        name="Llama 3.2 1B Instruct (Q4_K_M)",
        family="Llama",
        repo_id="bartowski/Llama-3.2-1B-Instruct-GGUF",
        filename="Llama-3.2-1B-Instruct-Q4_K_M.gguf",
        params_b=1.0,
        quant="Q4_K_M",
        size_bytes=807_694_464,
        context_length=131072,
        tasks=["chat"],
        license="llama3.2",
        description="Meta's lightweight Llama 3.2 1B model tuned for multilingual dialogue and quick summaries.",
        tags=["meta", "compact", "long-context"],
    ),
    CatalogModel(
        id="Qwen/Qwen2.5-1.5B-Instruct-GGUF:Q4_K_M",
        name="Qwen 2.5 1.5B Instruct (Q4_K_M)",
        family="Qwen",
        repo_id="Qwen/Qwen2.5-1.5B-Instruct-GGUF",
        filename="qwen2.5-1.5b-instruct-q4_k_m.gguf",
        params_b=1.5,
        quant="Q4_K_M",
        size_bytes=1_117_320_736,
        context_length=32768,
        tasks=["chat", "coding"],
        license="apache-2.0",
        description="Strong 1.5B all-rounder with solid multilingual and instruction-following quality.",
        tags=["balanced", "multilingual"],
    ),
    CatalogModel(
        id="bartowski/DeepSeek-R1-Distill-Qwen-1.5B-GGUF:Q4_K_M",
        name="DeepSeek-R1 Distill Qwen 1.5B (Q4_K_M)",
        family="DeepSeek",
        repo_id="bartowski/DeepSeek-R1-Distill-Qwen-1.5B-GGUF",
        filename="DeepSeek-R1-Distill-Qwen-1.5B-Q4_K_M.gguf",
        params_b=1.5,
        quant="Q4_K_M",
        size_bytes=1_117_320_800,
        context_length=32768,
        tasks=["reasoning", "coding"],
        license="mit",
        description="Compact chain-of-thought reasoning model distilled from DeepSeek-R1.",
        tags=["reasoning", "math", "compact"],
    ),
    CatalogModel(
        id="bartowski/gemma-2-2b-it-GGUF:Q4_K_M",
        name="Gemma 2 2B IT (Q4_K_M)",
        family="Gemma",
        repo_id="bartowski/gemma-2-2b-it-GGUF",
        filename="gemma-2-2b-it-Q4_K_M.gguf",
        params_b=2.0,
        quant="Q4_K_M",
        size_bytes=1_708_582_752,
        context_length=8192,
        tasks=["chat"],
        license="gemma",
        description="Reliable 2B Gemma 2 model with strong writing clarity on modest hardware.",
        tags=["google", "writing"],
    ),
    CatalogModel(
        id="Qwen/Qwen3-1.7B-GGUF:Q8_0",
        name="Qwen 3 1.7B (Q8_0)",
        family="Qwen",
        repo_id="Qwen/Qwen3-1.7B-GGUF",
        filename="Qwen3-1.7B-Q8_0.gguf",
        params_b=1.7,
        quant="Q8_0",
        size_bytes=1_834_426_016,
        context_length=32768,
        tasks=["chat", "reasoning"],
        license="apache-2.0",
        description="High-precision 8-bit quantization of Qwen 3 1.7B with strong reasoning fidelity.",
        tags=["q8", "high-precision", "thinking"],
    ),
    CatalogModel(
        id="ggml-org/Qwen2.5-VL-3B-Instruct-GGUF:Q4_K_M",
        name="Qwen 2.5 VL 3B Vision (Q4_K_M)",
        family="Qwen",
        repo_id="ggml-org/Qwen2.5-VL-3B-Instruct-GGUF",
        filename="Qwen2.5-VL-3B-Instruct-Q4_K_M.gguf",
        mmproj_filename="mmproj-Qwen2.5-VL-3B-Instruct-f16.gguf",
        params_b=3.0,
        quant="Q4_K_M",
        size_bytes=1_929_901_056,
        context_length=32768,
        tasks=["vision", "chat"],
        license="apache-2.0",
        description="Multimodal vision-language model capable of understanding images, charts, and screenshots.",
        tags=["vision", "multimodal", "ocr"],
    ),
    CatalogModel(
        id="bartowski/Llama-3.2-3B-Instruct-GGUF:Q4_K_M",
        name="Llama 3.2 3B Instruct (Q4_K_M)",
        family="Llama",
        repo_id="bartowski/Llama-3.2-3B-Instruct-GGUF",
        filename="Llama-3.2-3B-Instruct-Q4_K_M.gguf",
        params_b=3.0,
        quant="Q4_K_M",
        size_bytes=2_019_377_696,
        context_length=131072,
        tasks=["chat"],
        license="llama3.2",
        description="Versatile 3B Llama model great for laptops and 4-8 GB GPUs.",
        tags=["meta", "balanced", "long-context"],
    ),
    CatalogModel(
        id="Qwen/Qwen2.5-3B-Instruct-GGUF:Q4_K_M",
        name="Qwen 2.5 3B Instruct (Q4_K_M)",
        family="Qwen",
        repo_id="Qwen/Qwen2.5-3B-Instruct-GGUF",
        filename="qwen2.5-3b-instruct-q4_k_m.gguf",
        params_b=3.0,
        quant="Q4_K_M",
        size_bytes=2_104_932_768,
        context_length=32768,
        tasks=["chat", "coding"],
        license="other",
        description="Capable 3B instruction model with strong structured output and multilingual fluency.",
        tags=["balanced", "multilingual"],
    ),
    CatalogModel(
        id="bartowski/Phi-3.5-mini-instruct-GGUF:Q4_K_M",
        name="Phi-3.5 Mini Instruct (Q4_K_M)",
        family="Phi",
        repo_id="bartowski/Phi-3.5-mini-instruct-GGUF",
        filename="Phi-3.5-mini-instruct-Q4_K_M.gguf",
        params_b=3.8,
        quant="Q4_K_M",
        size_bytes=2_393_232_672,
        context_length=131072,
        tasks=["chat", "reasoning", "coding"],
        license="mit",
        description="Microsoft's MIT-licensed 3.8B powerhouse for logic, math, and concise reasoning.",
        tags=["microsoft", "mit", "reasoning"],
    ),
    CatalogModel(
        id="unsloth/gemma-3-4b-it-GGUF:Q4_K_M",
        name="Gemma 3 4B IT (Q4_K_M)",
        family="Gemma",
        repo_id="unsloth/gemma-3-4b-it-GGUF",
        filename="gemma-3-4b-it-Q4_K_M.gguf",
        params_b=4.0,
        quant="Q4_K_M",
        size_bytes=2_489_894_016,
        context_length=131072,
        tasks=["chat"],
        license="gemma",
        description="Google's 4B Gemma 3 generation offering impressive fluency in a 2.5 GB footprint.",
        tags=["google", "balanced"],
    ),
    CatalogModel(
        id="unsloth/Phi-4-mini-instruct-GGUF:Q4_K_M",
        name="Phi-4 Mini Instruct (Q4_K_M)",
        family="Phi",
        repo_id="unsloth/Phi-4-mini-instruct-GGUF",
        filename="Phi-4-mini-instruct-Q4_K_M.gguf",
        params_b=3.8,
        quant="Q4_K_M",
        size_bytes=2_491_874_272,
        context_length=131072,
        tasks=["chat", "reasoning", "coding"],
        license="mit",
        description="Microsoft Phi-4 Mini delivers dense reasoning and code quality under the MIT license.",
        tags=["microsoft", "mit", "coding"],
    ),
    CatalogModel(
        id="Qwen/Qwen3-4B-GGUF:Q4_K_M",
        name="Qwen 3 4B (Q4_K_M)",
        family="Qwen",
        repo_id="Qwen/Qwen3-4B-GGUF",
        filename="Qwen3-4B-Q4_K_M.gguf",
        params_b=4.0,
        quant="Q4_K_M",
        size_bytes=2_497_280_256,
        context_length=32768,
        tasks=["chat", "reasoning", "coding"],
        license="apache-2.0",
        description="Sweet-spot 4B Qwen 3 model rivaling much larger 7B–8B models in reasoning and coding.",
        tags=["sweet-spot", "thinking", "multilingual"],
    ),
    CatalogModel(
        id="bartowski/Mistral-7B-Instruct-v0.3-GGUF:Q4_K_M",
        name="Mistral 7B Instruct v0.3 (Q4_K_M)",
        family="Mistral",
        repo_id="bartowski/Mistral-7B-Instruct-v0.3-GGUF",
        filename="Mistral-7B-Instruct-v0.3-Q4_K_M.gguf",
        params_b=7.2,
        quant="Q4_K_M",
        size_bytes=4_372_812_000,
        context_length=32768,
        tasks=["chat"],
        license="apache-2.0",
        description="Classic Apache-2.0 7B workhorse with crisp instruction following and low refusal rate.",
        tags=["mistral", "7b", "apache"],
    ),
    CatalogModel(
        id="bartowski/DeepSeek-R1-Distill-Qwen-7B-GGUF:Q4_K_M",
        name="DeepSeek-R1 Distill Qwen 7B (Q4_K_M)",
        family="DeepSeek",
        repo_id="bartowski/DeepSeek-R1-Distill-Qwen-7B-GGUF",
        filename="DeepSeek-R1-Distill-Qwen-7B-Q4_K_M.gguf",
        params_b=7.6,
        quant="Q4_K_M",
        size_bytes=4_683_073_504,
        context_length=32768,
        tasks=["reasoning", "coding"],
        license="mit",
        description="Strong 7B reasoning specialist for step-by-step math, science, and algorithmic analysis.",
        tags=["reasoning", "math", "7b"],
    ),
    CatalogModel(
        id="Qwen/Qwen2.5-Coder-7B-Instruct-GGUF:Q4_K_M",
        name="Qwen 2.5 Coder 7B Instruct (Q4_K_M)",
        family="Qwen",
        repo_id="Qwen/Qwen2.5-Coder-7B-Instruct-GGUF",
        filename="qwen2.5-coder-7b-instruct-q4_k_m.gguf",
        params_b=7.6,
        quant="Q4_K_M",
        size_bytes=4_683_073_536,
        context_length=32768,
        tasks=["coding"],
        license="apache-2.0",
        description="Dedicated open-weights coding assistant across Python, TypeScript, Rust, C++, and SQL.",
        tags=["coding", "developer", "7b"],
    ),
    CatalogModel(
        id="bartowski/Meta-Llama-3.1-8B-Instruct-GGUF:Q4_K_M",
        name="Llama 3.1 8B Instruct (Q4_K_M)",
        family="Llama",
        repo_id="bartowski/Meta-Llama-3.1-8B-Instruct-GGUF",
        filename="Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf",
        params_b=8.0,
        quant="Q4_K_M",
        size_bytes=4_920_739_232,
        context_length=131072,
        tasks=["chat", "coding"],
        license="llama3.1",
        description="Flagship 8B Llama 3.1 general-purpose model with 128K context window.",
        tags=["meta", "8b", "long-context"],
    ),
    CatalogModel(
        id="Qwen/Qwen3-8B-GGUF:Q4_K_M",
        name="Qwen 3 8B (Q4_K_M)",
        family="Qwen",
        repo_id="Qwen/Qwen3-8B-GGUF",
        filename="Qwen3-8B-Q4_K_M.gguf",
        params_b=8.2,
        quant="Q4_K_M",
        size_bytes=5_027_783_488,
        context_length=32768,
        tasks=["chat", "reasoning", "coding"],
        license="apache-2.0",
        description="Flagship Qwen 3 8B model excelling at reasoning, coding, tool use, and multilingual chat.",
        tags=["flagship", "8b", "thinking", "multilingual"],
    ),
]


def evaluate_catalog(
    hardware: HardwareProfile,
    installed_ids: set[str] | None = None,
    task: str | None = None,
    compatibility: str | None = None,
    license_filter: str | None = None,
    max_size_gb: float | None = None,
    sort_by: Literal["recommended", "size_asc", "size_desc", "name"] = "recommended",
) -> list[CatalogEntryWithFit]:
    """Evaluate all curated catalog models against hardware and apply filters/sorting."""
    installed_set = installed_ids or set()
    entries: list[CatalogEntryWithFit] = []

    for model in CURATED_CATALOG:
        if task and task != "all" and task not in model.tasks:
            continue
        if license_filter and license_filter != "all" and model.license.lower() != license_filter.lower():
            continue
        size_gb = model.size_bytes / (1024**3)
        if max_size_gb is not None and size_gb > max_size_gb:
            continue

        fit = estimate_compatibility(
            size_bytes=model.size_bytes,
            hardware=hardware,
            context_length=min(4096, model.context_length),
            params_b=model.params_b,
        )
        if compatibility and compatibility != "all" and fit.status != compatibility:
            continue

        is_installed = model.id in installed_set or model.filename in installed_set
        entries.append(
            CatalogEntryWithFit(
                model=model,
                compatibility=fit,
                installed=is_installed,
                recommended=False,
            )
        )

    # Pick the single best-fit recommended model (largest runs_great that fits comfortably)
    great_entries = [e for e in entries if e.compatibility.status == "runs_great"]
    if great_entries:
        # Prefer general chat models around 1.5B-4B if runs_great, else largest runs_great
        best = max(
            great_entries,
            key=lambda e: (
                "chat" in e.model.tasks,
                e.model.params_b if e.model.params_b <= 8.5 else 0,
                e.model.size_bytes,
            ),
        )
        best.recommended = True
    elif entries:
        # Otherwise pick smallest runs_slowly
        slow_entries = [e for e in entries if e.compatibility.status == "runs_slowly"]
        if slow_entries:
            best = min(slow_entries, key=lambda e: e.model.size_bytes)
            best.recommended = True

    rank_order = {"runs_great": 0, "runs_slowly": 1, "too_large": 2}
    if sort_by == "recommended":
        entries.sort(
            key=lambda e: (
                not e.recommended,
                rank_order[e.compatibility.status],
                -e.model.params_b if e.compatibility.status == "runs_great" else e.model.size_bytes,
            )
        )
    elif sort_by == "size_asc":
        entries.sort(key=lambda e: e.model.size_bytes)
    elif sort_by == "size_desc":
        entries.sort(key=lambda e: -e.model.size_bytes)
    elif sort_by == "name":
        entries.sort(key=lambda e: e.model.name.lower())

    return entries
