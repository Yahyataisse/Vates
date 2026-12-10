"""Tests for hardware detection, compatibility estimation, and curated catalog."""

from vates.core.catalog import CURATED_CATALOG, estimate_compatibility, evaluate_catalog
from vates.core.hardware import GPUInfo, HardwareProfile, detect_hardware


def _make_hw(ram_gb: float, vram_gb: float = 0.0, accel: str = "cpu", cores: int = 8) -> HardwareProfile:
    gpus = (
        [
            GPUInfo(
                name="Test GPU",
                vendor="nvidia" if accel == "cuda" else "apple",
                backend=accel,  # type: ignore[arg-type]
                vram_total_gb=vram_gb,
                vram_free_gb=vram_gb,
            )
        ]
        if vram_gb > 0
        else []
    )
    return HardwareProfile(
        os_name="Linux",
        os_release="6.8",
        architecture="x86_64",
        cpu_model="Test CPU",
        cpu_cores_physical=cores,
        cpu_cores_logical=cores * 2,
        ram_total_gb=ram_gb,
        ram_available_gb=ram_gb * 0.8,
        gpus=gpus,
        total_vram_gb=vram_gb,
        best_accelerator=accel,  # type: ignore[arg-type]
        disk_free_gb=100.0,
        disk_total_gb=500.0,
        disk_path="/tmp",
    )


def test_detect_hardware_returns_valid_profile() -> None:
    hw = detect_hardware()
    assert hw.cpu_cores_logical >= 1
    assert hw.ram_total_gb > 0
    assert hw.disk_total_gb > 0
    assert hw.best_accelerator in {"cuda", "rocm", "metal", "cpu"}


def test_compatibility_gpu_full_offload() -> None:
    hw = _make_hw(ram_gb=32.0, vram_gb=12.0, accel="cuda")
    fit = estimate_compatibility(5_000_000_000, hw, params_b=8.0)
    assert fit.status == "runs_great"
    assert fit.estimated_offload == "full_gpu"


def test_compatibility_too_large_low_ram() -> None:
    hw = _make_hw(ram_gb=4.0, vram_gb=0.0, accel="cpu", cores=4)
    fit = estimate_compatibility(5_000_000_000, hw, params_b=8.0)
    assert fit.status == "too_large"


def test_compatibility_runs_slowly_cpu_medium_model() -> None:
    hw = _make_hw(ram_gb=16.0, vram_gb=0.0, accel="cpu", cores=4)
    fit = estimate_compatibility(4_500_000_000, hw, params_b=7.0)
    assert fit.status == "runs_slowly"


def test_curated_catalog_has_recommended_and_filters() -> None:
    hw = _make_hw(ram_gb=16.0, vram_gb=0.0, accel="cpu", cores=8)
    all_entries = evaluate_catalog(hw)
    assert len(all_entries) == len(CURATED_CATALOG)
    assert sum(1 for e in all_entries if e.recommended) == 1

    coding = evaluate_catalog(hw, task="coding")
    assert all("coding" in e.model.tasks for e in coding)

    mit_only = evaluate_catalog(hw, license_filter="mit")
    assert all(e.model.license == "mit" for e in mit_only)
