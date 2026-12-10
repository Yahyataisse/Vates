"""Environment, GPU driver, backend, and storage diagnostics ('vates doctor')."""

from __future__ import annotations

import os
import socket
import sys
from typing import Literal

from pydantic import BaseModel

from vates.core.backends.registry import BackendRegistry
from vates.core.config import ConfigManager
from vates.core.hardware import HardwareProfile, detect_hardware


class DiagnosticCheck(BaseModel):
    name: str
    status: Literal["ok", "warn", "error"]
    summary: str
    advice: str | None = None


class DoctorReport(BaseModel):
    healthy: bool
    hardware: HardwareProfile
    checks: list[DiagnosticCheck]


def run_doctor(config: ConfigManager, backends: BackendRegistry) -> DoctorReport:
    """Inspect Python runtime, GPU drivers, backends, storage, and network port."""
    hw = detect_hardware(config.models_dir)
    checks: list[DiagnosticCheck] = []

    # 1. Python version
    py_ok = sys.version_info >= (3, 10)
    checks.append(
        DiagnosticCheck(
            name="Python Runtime",
            status="ok" if py_ok else "error",
            summary=f"Python {sys.version.split()[0]} ({hw.os_name} {hw.architecture})",
            advice=None if py_ok else "Upgrade to Python 3.10 or newer.",
        )
    )

    # 2. Memory & Disk
    disk_status: Literal["ok", "warn", "error"] = (
        "ok" if hw.disk_free_gb >= 5.0 else ("warn" if hw.disk_free_gb >= 1.5 else "error")
    )
    checks.append(
        DiagnosticCheck(
            name="Storage & Disk Space",
            status=disk_status,
            summary=f"{hw.disk_free_gb:.1f} GB free at {config.models_dir}",
            advice=(
                None
                if disk_status == "ok"
                else "Free up disk space or change models_dir in Settings for larger models."
            ),
        )
    )

    # 3. GPU / Accelerator
    if hw.gpus:
        gpu_desc = "; ".join(f"{g.name} ({g.vram_total_gb:.1f} GB {g.backend.upper()})" for g in hw.gpus)
        checks.append(
            DiagnosticCheck(
                name="GPU Accelerator",
                status="ok",
                summary=gpu_desc,
            )
        )
    else:
        checks.append(
            DiagnosticCheck(
                name="GPU Accelerator",
                status="warn",
                summary="No dedicated GPU detected; CPU inference mode active.",
                advice="Models up to ~3B–4B Q4_K_M run comfortably on modern multi-core CPUs.",
            )
        )

    # 4. Backends
    for st in backends.list_statuses(hw):
        if st.name == "llamacpp":
            checks.append(
                DiagnosticCheck(
                    name="Backend: llama.cpp",
                    status="ok" if st.available else "error",
                    summary=st.details,
                    advice=None if st.available else "Install with: pip install 'vates[llamacpp]'",
                )
            )
        else:
            checks.append(
                DiagnosticCheck(
                    name=f"Backend: {st.name}",
                    status="ok" if st.available else "warn",
                    summary=st.details,
                )
            )

    # 5. Directory permissions
    writable = os.access(config.models_dir, os.W_OK)
    checks.append(
        DiagnosticCheck(
            name="Models Directory Permissions",
            status="ok" if writable else "error",
            summary=f"{config.models_dir} ({'writable' if writable else 'not writable'})",
            advice=None if writable else f"Grant write permissions to {config.models_dir}",
        )
    )

    # 6. Configured port check
    port = config.settings.port
    host = config.settings.host
    port_free = True
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            if s.connect_ex((host, port)) == 0:
                port_free = False
    except OSError:
        pass
    checks.append(
        DiagnosticCheck(
            name="Local Server Port",
            status="ok" if port_free else "warn",
            summary=f"{host}:{port} ({'available' if port_free else 'already in use'})",
            advice=None if port_free else "Another process or Vates instance is listening on this port.",
        )
    )

    healthy = not any(c.status == "error" for c in checks)
    return DoctorReport(healthy=healthy, hardware=hw, checks=checks)
