"""Cross-platform hardware detection (OS, CPU, RAM, GPU/VRAM, Disk)."""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
from pathlib import Path
from typing import Literal

import psutil
from pydantic import BaseModel, Field


class GPUInfo(BaseModel):
    """Detected GPU accelerator details."""

    name: str
    vendor: Literal["nvidia", "amd", "apple", "intel", "unknown"] = "unknown"
    backend: Literal["cuda", "rocm", "metal", "vulkan", "cpu"] = "cpu"
    vram_total_gb: float = 0.0
    vram_free_gb: float = 0.0
    driver_version: str | None = None
    unified_memory: bool = False


class HardwareProfile(BaseModel):
    """Complete hardware snapshot used for model compatibility & backend selection."""

    os_name: str
    os_release: str
    architecture: str
    cpu_model: str
    cpu_cores_physical: int
    cpu_cores_logical: int
    cpu_features: list[str] = Field(default_factory=list)
    ram_total_gb: float
    ram_available_gb: float
    gpus: list[GPUInfo] = Field(default_factory=list)
    total_vram_gb: float = 0.0
    best_accelerator: Literal["cuda", "rocm", "metal", "cpu"] = "cpu"
    recommended_backend: str = "llamacpp"
    disk_free_gb: float
    disk_total_gb: float
    disk_path: str


def _bytes_to_gb(val: int | float) -> float:
    return round(val / (1024**3), 2)


def _detect_cpu_model() -> tuple[str, list[str]]:
    system = platform.system()
    model = platform.processor() or platform.machine()
    features: list[str] = []

    if system == "Linux":
        try:
            cpuinfo = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="ignore")
            for line in cpuinfo.splitlines():
                if line.startswith("model name") and ":" in line:
                    model = line.split(":", 1)[1].strip()
                    break
            for line in cpuinfo.splitlines():
                if line.startswith("flags") and ":" in line:
                    flags = set(line.split(":", 1)[1].split())
                    for feat in ("avx512f", "avx2", "avx", "fma", "f16c", "neon", "asimd"):
                        if feat in flags:
                            features.append(feat.upper())
                    break
        except OSError:
            pass
    elif system == "Darwin":
        try:
            out = subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.brand_string"], text=True, timeout=2
            ).strip()
            if out:
                model = out
        except Exception:
            if platform.machine().lower() in {"arm64", "aarch64"}:
                model = "Apple Silicon"
        if platform.machine().lower() in {"arm64", "aarch64"}:
            features.extend(["NEON", "AMX", "METAL"])
    elif system == "Windows":
        model = os.environ.get("PROCESSOR_IDENTIFIER", model)

    return model, features


def _detect_nvidia_gpus() -> list[GPUInfo]:
    if not shutil.which("nvidia-smi"):
        return []
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.free,driver_version",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=4,
            stderr=subprocess.DEVNULL,
        )
        gpus: list[GPUInfo] = []
        for line in out.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 3:
                name = parts[0]
                total_mb = float(parts[1]) if parts[1].replace(".", "", 1).isdigit() else 0.0
                free_mb = float(parts[2]) if parts[2].replace(".", "", 1).isdigit() else total_mb
                driver = parts[3] if len(parts) > 3 else None
                gpus.append(
                    GPUInfo(
                        name=name,
                        vendor="nvidia",
                        backend="cuda",
                        vram_total_gb=round(total_mb / 1024, 2),
                        vram_free_gb=round(free_mb / 1024, 2),
                        driver_version=driver,
                    )
                )
        return gpus
    except Exception:
        return []


def _detect_amd_gpus() -> list[GPUInfo]:
    gpus: list[GPUInfo] = []
    # 1. Try rocm-smi if available
    if shutil.which("rocm-smi"):
        try:
            out = subprocess.check_output(
                ["rocm-smi", "--showmeminfo", "vram", "--csv"],
                text=True,
                timeout=4,
                stderr=subprocess.DEVNULL,
            )
            for line in out.strip().splitlines()[1:]:
                cols = [c.strip() for c in line.split(",")]
                if len(cols) >= 3 and cols[1].isdigit():
                    total_b = int(cols[1])
                    used_b = int(cols[2]) if cols[2].isdigit() else 0
                    gpus.append(
                        GPUInfo(
                            name=f"AMD ROCm GPU ({cols[0]})",
                            vendor="amd",
                            backend="rocm",
                            vram_total_gb=_bytes_to_gb(total_b),
                            vram_free_gb=_bytes_to_gb(max(0, total_b - used_b)),
                        )
                    )
            if gpus:
                return gpus
        except Exception:
            pass

    # 2. Fallback on Linux: inspect /sys/class/drm/card*/device/mem_info_vram_total
    if platform.system() == "Linux":
        drm_root = Path("/sys/class/drm")
        if drm_root.exists():
            seen_slots: set[str] = set()
            for card_dir in sorted(drm_root.glob("card[0-9]*")):
                dev_dir = card_dir / "device"
                vram_file = dev_dir / "mem_info_vram_total"
                vendor_file = dev_dir / "vendor"
                if not vram_file.exists():
                    continue
                try:
                    vendor_hex = vendor_file.read_text().strip().lower() if vendor_file.exists() else ""
                    if vendor_hex != "0x1002":
                        continue
                    slot = dev_dir.resolve().name
                    if slot in seen_slots:
                        continue
                    seen_slots.add(slot)
                    total_b = int(vram_file.read_text().strip())
                    used_file = dev_dir / "mem_info_vram_used"
                    used_b = int(used_file.read_text().strip()) if used_file.exists() else 0
                    if total_b < 256 * 1024 * 1024:
                        continue
                    name = _lookup_pci_gpu_name(slot) or "AMD Radeon GPU"
                    has_rocm = Path("/dev/kfd").exists() or bool(shutil.which("rocminfo"))
                    gpus.append(
                        GPUInfo(
                            name=name,
                            vendor="amd",
                            backend="rocm" if has_rocm else "vulkan",
                            vram_total_gb=_bytes_to_gb(total_b),
                            vram_free_gb=_bytes_to_gb(max(0, total_b - used_b)),
                        )
                    )
                except Exception:
                    continue
    return gpus


def _lookup_pci_gpu_name(pci_slot: str) -> str | None:
    if not shutil.which("lspci"):
        return None
    try:
        out = subprocess.check_output(
            ["lspci", "-s", pci_slot], text=True, timeout=2, stderr=subprocess.DEVNULL
        ).strip()
        if ":" in out:
            desc = out.split(":", 2)[-1].strip()
            return re.sub(r"\s*\(rev [0-9a-fA-F]+\)$", "", desc)
    except Exception:
        return None
    return None


def _detect_apple_gpu(ram_total_gb: float, ram_available_gb: float) -> list[GPUInfo]:
    if platform.system() != "Darwin":
        return []
    arch = platform.machine().lower()
    if arch in {"arm64", "aarch64"}:
        # Apple Silicon shares ~75% of unified RAM as Metal GPU memory
        usable_vram = round(ram_total_gb * 0.75, 2)
        return [
            GPUInfo(
                name="Apple Silicon Unified GPU (Metal)",
                vendor="apple",
                backend="metal",
                vram_total_gb=usable_vram,
                vram_free_gb=round(min(usable_vram, ram_available_gb), 2),
                unified_memory=True,
            )
        ]
    return []


def detect_hardware(disk_target: Path | None = None) -> HardwareProfile:
    """Detect OS, CPU, RAM, GPUs/VRAM, and available disk space."""
    mem = psutil.virtual_memory()
    ram_total_gb = _bytes_to_gb(mem.total)
    ram_available_gb = _bytes_to_gb(mem.available)
    cpu_model, cpu_features = _detect_cpu_model()

    gpus: list[GPUInfo] = []
    gpus.extend(_detect_nvidia_gpus())
    gpus.extend(_detect_amd_gpus())
    if not gpus:
        gpus.extend(_detect_apple_gpu(ram_total_gb, ram_available_gb))

    best_accelerator: Literal["cuda", "rocm", "metal", "cpu"] = "cpu"
    for g in gpus:
        if g.backend == "cuda":
            best_accelerator = "cuda"
            break
        if g.backend == "metal":
            best_accelerator = "metal"
            break
        if g.backend == "rocm":
            best_accelerator = "rocm"

    total_vram_gb = round(sum(g.vram_total_gb for g in gpus), 2)

    target = (disk_target or Path.home()).resolve()
    while not target.exists() and target != target.parent:
        target = target.parent
    usage = shutil.disk_usage(target)

    return HardwareProfile(
        os_name=platform.system(),
        os_release=platform.release(),
        architecture=platform.machine(),
        cpu_model=cpu_model,
        cpu_cores_physical=psutil.cpu_count(logical=False) or 1,
        cpu_cores_logical=psutil.cpu_count(logical=True) or 1,
        cpu_features=cpu_features,
        ram_total_gb=ram_total_gb,
        ram_available_gb=ram_available_gb,
        gpus=gpus,
        total_vram_gb=total_vram_gb,
        best_accelerator=best_accelerator,
        recommended_backend="llamacpp",
        disk_free_gb=_bytes_to_gb(usage.free),
        disk_total_gb=_bytes_to_gb(usage.total),
        disk_path=str(target),
    )
