"""Typer CLI entrypoint for Vates."""

from __future__ import annotations

import asyncio
import webbrowser

import typer
import uvicorn
from rich.console import Console
from rich.markup import escape as rich_escape
from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)
from rich.table import Table

from vates import __app_name__, __author__, __license__, __motto__, __version__
from vates.api.app import create_app
from vates.cli.tui import print_roman_banner, run_interactive_chat
from vates.core.benchmark import run_benchmark
from vates.core.catalog import estimate_compatibility
from vates.core.doctor import run_doctor
from vates.core.huggingface import inspect_repo, search_models
from vates.core.runtime import VatesRuntime

app = typer.Typer(
    name="vates",
    help=f"{__app_name__} ({__motto__}) — Local-first Roman-inspired AI chat & Hugging Face model runtime.",
    no_args_is_help=False,
)
console = Console()


def _version_callback(value: bool) -> None:
    if value:
        console.print(
            f"[bold #E0B84C]{__app_name__}[/] v{__version__} · {__motto__} · "
            f"{__license__} License · Author: [bold]{__author__}[/]"
        )
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    version: bool = typer.Option(
        False, "--version", "-V", callback=_version_callback, is_eager=True, help="Show version and author."
    ),
) -> None:
    """Launch the Vates Web UI and local API server if no subcommand is given."""
    if ctx.invoked_subcommand is None:
        serve()


@app.command()
def serve(
    host: str | None = typer.Option(None, "--host", help="Bind host (default 127.0.0.1)."),
    port: int | None = typer.Option(None, "--port", help="Bind port (default 8420)."),
    open_browser: bool = typer.Option(False, "--open", help="Open Web UI in default browser."),
    reload: bool = typer.Option(False, "--reload", help="Enable auto-reload for development."),
) -> None:
    """Start the Vates Web UI, REST API, and OpenAI-compatible server."""
    rt = VatesRuntime()
    bind_host = host or rt.config.settings.host
    bind_port = port or rt.config.settings.port
    url = f"http://{bind_host}:{bind_port}"
    print_roman_banner(console, subtitle=f"Web UI & OpenAI API → {url}")
    if open_browser:
        webbrowser.open(url)
    fastapi_app = create_app(rt)
    try:
        uvicorn.run(fastapi_app, host=bind_host, port=bind_port, reload=reload, log_level="info")
    finally:
        rt.close()


@app.command()
def chat(
    model: str | None = typer.Option(None, "--model", "-m", help="Installed model ID or name."),
    system: str | None = typer.Option(None, "--system", "-s", help="Initial system prompt."),
) -> None:
    """Open the interactive streaming terminal chat TUI."""
    rt = VatesRuntime()
    try:
        asyncio.run(run_interactive_chat(rt, console, model_id=model, system_prompt=system))
    finally:
        rt.close()


@app.command()
def hardware() -> None:
    """Detect and display local CPU, RAM, GPU/VRAM, and disk hardware."""
    rt = VatesRuntime()
    try:
        hw = rt.get_hardware(refresh=True)
        print_roman_banner(console, subtitle="Hardware Profile")
        tbl = Table(border_style="#9D5BB2", show_header=False)
        tbl.add_column("Key", style="bold #E0B84C")
        tbl.add_column("Value")
        tbl.add_row("OS / Arch", f"{hw.os_name} {hw.os_release} ({hw.architecture})")
        tbl.add_row("CPU", f"{hw.cpu_model} ({hw.cpu_cores_physical}C / {hw.cpu_cores_logical}T)")
        tbl.add_row("CPU Features", ", ".join(hw.cpu_features) or "Standard")
        tbl.add_row("Memory (RAM)", f"{hw.ram_available_gb:.1f} GB free / {hw.ram_total_gb:.1f} GB total")
        if hw.gpus:
            for idx, g in enumerate(hw.gpus, start=1):
                tbl.add_row(
                    f"GPU {idx}",
                    f"{g.name} · {g.vram_total_gb:.1f} GB VRAM ({g.backend.upper()})",
                )
        else:
            tbl.add_row("GPUs", "None detected (CPU mode)")
        tbl.add_row("Best Accelerator", hw.best_accelerator.upper())
        tbl.add_row("Disk Free", f"{hw.disk_free_gb:.1f} GB free at {hw.disk_path}")
        console.print(tbl)
    finally:
        rt.close()


@app.command()
def models(
    installed_only: bool = typer.Option(False, "--installed", "-i", help="Show only installed models."),
    task: str | None = typer.Option(None, "--task", "-t", help="Filter catalog by task (chat, coding, reasoning, vision)."),
) -> None:
    """List installed models and hardware-matched Hugging Face catalog recommendations."""
    rt = VatesRuntime()
    try:
        installed = rt.storage.list_models()
        inst_tbl = Table(title="Installed Local Models", border_style="#9D5BB2")
        inst_tbl.add_column("ID", style="bold #E0B84C")
        inst_tbl.add_column("Quant")
        inst_tbl.add_column("Size")
        inst_tbl.add_column("Default")
        for m in installed:
            inst_tbl.add_row(
                m["id"],
                m.get("quant", "GGUF"),
                f"{m['size_bytes'] / (1024**3):.2f} GB",
                "★" if m.get("is_default") else "",
            )
        console.print(inst_tbl if installed else "[dim]No models installed locally yet.[/]")

        if installed_only:
            return

        cat = rt.get_catalog(task=task)
        cat_tbl = Table(title="Curated Hugging Face Catalog (Hardware Matched)", border_style="#E0B84C")
        cat_tbl.add_column("Fit", no_wrap=True)
        cat_tbl.add_column("Repo / ID", style="bold")
        cat_tbl.add_column("Size")
        cat_tbl.add_column("Tasks")
        cat_tbl.add_column("License")
        badge = {
            "runs_great": "[green]✅ Runs great[/]",
            "runs_slowly": "[yellow]⚠️ Runs slowly[/]",
            "too_large": "[red]❌ Too large[/]",
        }
        for entry in cat:
            m = entry["model"]
            c = entry["compatibility"]
            star = " ★" if entry["recommended"] else ""
            cat_tbl.add_row(
                badge[c["status"]],
                f"{m['repo_id']} ({m['quant']}){star}",
                f"{m['size_bytes'] / (1024**3):.2f} GB",
                ", ".join(m["tasks"]),
                m["license"],
            )
        console.print(cat_tbl)
    finally:
        rt.close()


@app.command()
def search(
    query: str = typer.Argument(..., help="Search query for Hugging Face Hub."),
    limit: int = typer.Option(15, "--limit", "-n", help="Max results."),
    all_formats: bool = typer.Option(False, "--all", help="Include non-GGUF repos."),
) -> None:
    """Search Hugging Face Hub live for open-source models."""
    rt = VatesRuntime()
    try:
        results = asyncio.run(
            search_models(query, limit=limit, gguf_only=not all_formats, token=rt.config.get_hf_token())
        )
        tbl = Table(title=f"Hugging Face Search: '{query}'", border_style="#9D5BB2")
        tbl.add_column("Repo ID", style="bold #E0B84C")
        tbl.add_column("Downloads", justify="right")
        tbl.add_column("Likes", justify="right")
        tbl.add_column("License")
        tbl.add_column("GGUF")
        for r in results:
            tbl.add_row(
                r.repo_id,
                f"{r.downloads:,}",
                f"{r.likes:,}",
                r.license or "-",
                "✓" if r.has_gguf else "-",
            )
        console.print(tbl)
    finally:
        rt.close()


@app.command()
def install(
    repo_id: str = typer.Argument(..., help="Hugging Face repo ID (e.g. Qwen/Qwen3-8B or unsloth/Qwen3-0.6B-GGUF)."),
    file: str | None = typer.Option(None, "--file", "-f", help="Specific GGUF filename to download."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Auto-select best Q4_K_M / top GGUF file."),
) -> None:
    """Inspect a Hugging Face repository, select a quantization, and download it locally."""
    rt = VatesRuntime()

    async def _install_flow() -> None:
        hw = rt.get_hardware()
        info = await inspect_repo(repo_id, token=rt.config.get_hf_token())
        if not info.exists or info.requires_auth:
            console.print(f"[red]{info.error}[/]")
            raise typer.Exit(code=1)

        chosen_repo = info.repo_id
        ggufs = [f for f in info.gguf_files if not f.is_mmproj]

        if not ggufs and info.suggested_gguf_repos:
            console.print(
                f"[yellow]'{info.repo_id}' contains base weights without GGUF files.[/]\n"
                f"Found matching GGUF repositories:"
            )
            for idx, sug in enumerate(info.suggested_gguf_repos, start=1):
                console.print(f"  [{idx}] {sug.repo_id} ({sug.downloads:,} downloads)")
            pick_idx = 1 if yes else int(typer.prompt("Select GGUF repo number", default="1"))
            chosen_repo = info.suggested_gguf_repos[pick_idx - 1].repo_id
            info = await inspect_repo(chosen_repo, token=rt.config.get_hf_token())
            ggufs = [f for f in info.gguf_files if not f.is_mmproj]

        if not ggufs:
            console.print(f"[red]No GGUF files found in {chosen_repo}.[/]")
            raise typer.Exit(code=1)

        target_file = None
        if file:
            target_file = next((f for f in ggufs if f.filename == file), None)
            if not target_file:
                console.print(f"[red]File '{file}' not found in {chosen_repo}.[/]")
                raise typer.Exit(code=1)
        elif yes:
            target_file = ggufs[0]
        else:
            tbl = Table(title=f"Available Quantizations in {chosen_repo}", border_style="#E0B84C")
            tbl.add_column("#", style="bold #E0B84C")
            tbl.add_column("Filename")
            tbl.add_column("Quant")
            tbl.add_column("Size")
            tbl.add_column("Fit")
            for idx, f in enumerate(ggufs[:15], start=1):
                fit = estimate_compatibility(f.size_bytes, hw)
                icon = "✅" if fit.status == "runs_great" else ("⚠️" if fit.status == "runs_slowly" else "❌")
                tbl.add_row(
                    str(idx),
                    f.filename,
                    f.quant or "-",
                    f"{f.size_bytes / (1024**3):.2f} GB",
                    f"{icon} {fit.label}",
                )
            console.print(tbl)
            pick = int(typer.prompt("Choose file number", default="1"))
            target_file = ggufs[pick - 1]

        mmproj = next((f.filename for f in info.gguf_files if f.is_mmproj), None)
        job = await rt.downloads.enqueue(
            repo_id=chosen_repo,
            filename=target_file.filename,
            total_bytes=target_file.size_bytes,
            expected_sha256=target_file.sha256,
            mmproj_filename=mmproj,
        )

        task_ref = rt.downloads._tasks[job.id]
        with Progress(
            TextColumn("[bold #E0B84C]{task.description}"),
            BarColumn(bar_width=32),
            DownloadColumn(),
            TransferSpeedColumn(),
            TimeRemainingColumn(),
            console=console,
        ) as progress:
            ptask = progress.add_task(target_file.filename, total=target_file.size_bytes or None)
            while not task_ref.done():
                j = rt.downloads.jobs[job.id]
                progress.update(ptask, completed=j.downloaded_bytes, total=j.total_bytes or None)
                await asyncio.sleep(0.2)
            j = rt.downloads.jobs[job.id]
            progress.update(ptask, completed=j.downloaded_bytes, total=j.total_bytes or j.downloaded_bytes)

        final_job = rt.downloads.jobs[job.id]
        if final_job.status != "completed":
            console.print(f"[red]Download failed: {final_job.error}[/]")
            raise typer.Exit(code=1)
        console.print(f"[green]Installed {chosen_repo} ({target_file.filename}) to {final_job.dest_path}[/]")

    try:
        asyncio.run(_install_flow())
    finally:
        rt.close()


@app.command("import")
def import_model(
    path: str = typer.Argument(..., help="Path to an existing local .gguf file."),
    copy: bool = typer.Option(False, "--copy", help="Copy file into ~/.vates/models instead of referencing in-place."),
) -> None:
    """Import an existing local GGUF model file into the Vates library."""
    rt = VatesRuntime()
    try:
        meta = rt.downloads.import_local_gguf(path, copy_to_library=copy)
        saved = rt.storage.upsert_model(meta)
        console.print(f"[green]Imported '{saved['name']}' ({saved['quant']}) as ID '{saved['id']}'.[/]")
    finally:
        rt.close()


@app.command()
def doctor() -> None:
    """Diagnose Python environment, GPU drivers, backends, permissions, and ports."""
    rt = VatesRuntime()
    try:
        report = run_doctor(rt.config, rt.backends)
        print_roman_banner(console, subtitle="Vates System Diagnostics")
        tbl = Table(border_style="#9D5BB2")
        tbl.add_column("Check", style="bold")
        tbl.add_column("Status")
        tbl.add_column("Details")
        tbl.add_column("Advice")
        badges = {
            "ok": "[green]● OK[/]",
            "warn": "[yellow]▲ WARN[/]",
            "error": "[red]✖ ERROR[/]",
        }
        for c in report.checks:
            tbl.add_row(
                rich_escape(c.name),
                badges[c.status],
                rich_escape(c.summary),
                rich_escape(c.advice or ""),
            )
        console.print(tbl)
        if not report.healthy:
            raise typer.Exit(code=1)
    finally:
        rt.close()


@app.command()
def benchmark(
    model_id: str | None = typer.Argument(None, help="Installed model ID (defaults to default model)."),
) -> None:
    """Run a quick local inference benchmark (TTFT & tokens/sec) and save results."""
    rt = VatesRuntime()
    try:
        target = rt.storage.get_model(model_id) if model_id else rt.storage.get_default_model()
        if not target:
            console.print("[red]No installed model found to benchmark.[/]")
            raise typer.Exit(code=1)
        console.print(f"[#E0B84C]Benchmarking {target['name']}...[/]")
        res = asyncio.run(
            run_benchmark(target["id"], rt.storage, rt.backends, rt.get_hardware())
        )
        console.print(
            f"[green]Done![/] Speed: [bold]{res['tokens_per_sec']} tok/s[/] · "
            f"TTFT: {res['ttft_ms']} ms · Tokens: {res['completion_tokens']} · RSS: {res['ram_mb']} MB"
        )
    finally:
        rt.close()


@app.command()
def about() -> None:
    """Show Vates metadata, license, and authorship."""
    print_roman_banner(
        console,
        subtitle=f"{__app_name__} v{__version__} · {__license__} License · Author: {__author__}",
    )
