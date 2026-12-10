"""Interactive Rich + prompt_toolkit terminal chat TUI for Vates."""

from __future__ import annotations

import asyncio
import contextlib
import time
from pathlib import Path

from prompt_toolkit import PromptSession
from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
from prompt_toolkit.completion import WordCompleter
from prompt_toolkit.history import FileHistory
from rich.console import Console
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table

from vates import __author__, __motto__, __version__
from vates.core.backends.base import ChatMessage, GenerationParams
from vates.core.runtime import VatesRuntime

ROMAN_NUMERALS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]

SLASH_COMMANDS = [
    "/model",
    "/system",
    "/clear",
    "/save",
    "/load",
    "/params",
    "/rag",
    "/stats",
    "/help",
    "/exit",
]


def _roman(idx: int) -> str:
    return ROMAN_NUMERALS[idx] if idx < len(ROMAN_NUMERALS) else str(idx + 1)


def print_roman_banner(console: Console, subtitle: str = "") -> None:
    """Render the Roman-inspired Vates terminal crest."""
    crest = (
        "[bold #E0B84C]      ✦   V A T E S   ✦[/]\n"
        f"[#9D5BB2]  ━━━ ❖ {__motto__} ❖ ━━━[/]\n"
        f"[dim]v{__version__} · Local-First AI Oracle · MIT · by {__author__}[/]"
    )
    if subtitle:
        crest += f"\n[#E0B84C]{subtitle}[/]"
    console.print(
        Panel.fit(
            crest,
            border_style="#9D5BB2",
            padding=(0, 3),
        )
    )


def _print_help(console: Console) -> None:
    table = Table(title="Vates Forum Commands", border_style="#9D5BB2", show_header=True)
    table.add_column("Command", style="bold #E0B84C")
    table.add_column("Description", style="white")
    rows = [
        ("/model [id]", "List installed models or switch the active model"),
        ("/system [text|preset]", "Show/set system prompt or apply persona (e.g. Roman Scholar)"),
        ("/params [k=v]", "View or update temperature, top_p, top_k, max_tokens, repeat_penalty"),
        ("/rag [on|off]", "Toggle local document retrieval (RAG) context"),
        ("/save [path]", "Export the active conversation to Markdown or JSON"),
        ("/load [conv_id]", "List recent conversations or load one by ID"),
        ("/clear", "Start a new conversation"),
        ("/stats", "Show loaded model, RAM usage, and last speed stats"),
        ("/help", "Display this command reference"),
        ("/exit", "Leave the Vates Forum"),
    ]
    for cmd, desc in rows:
        table.add_row(cmd, desc)
    console.print(table)


async def run_interactive_chat(
    rt: VatesRuntime,
    console: Console,
    model_id: str | None = None,
    system_prompt: str | None = None,
) -> None:
    """Run the interactive streaming TUI chat loop."""
    installed = rt.storage.list_models()
    if not installed:
        console.print(
            "[bold red]No local models installed yet.[/]\n"
            "Run [bold #E0B84C]vates models[/] to inspect recommendations, or "
            "[bold #E0B84C]vates install unsloth/Qwen3-0.6B-GGUF[/] to install a starter model."
        )
        return

    loaded_meta = await rt.ensure_model_loaded(model_id)
    default_sys = system_prompt or "You are Vates, a wise, accurate, and concise local AI assistant."
    conv = rt.storage.create_conversation(
        title="Terminal Dialogue",
        model_id=loaded_meta["id"],
        system_prompt=default_sys,
    )
    params = GenerationParams(context_length=rt.config.settings.context_length)
    use_rag = False
    last_stats: dict = {}
    turn_idx = 0

    print_roman_banner(
        console,
        subtitle=f"Oracle: {loaded_meta['name']} ({loaded_meta['quant']}) · Type /help for commands",
    )

    history_file = rt.config.home / "cli_history"
    session: PromptSession[str] = PromptSession(
        history=FileHistory(str(history_file)),
        auto_suggest=AutoSuggestFromHistory(),
        completer=WordCompleter(SLASH_COMMANDS, ignore_case=True),
    )

    while True:
        try:
            prompt_label = f"[{_roman(turn_idx)}] You › "
            user_input = (await session.prompt_async(prompt_label)).strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[#E0B84C]Vale![/] Leaving Vates.")
            break

        if not user_input:
            continue

        if user_input.startswith("/"):
            parts = user_input.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in {"/exit", "/quit"}:
                console.print("[#E0B84C]Vale![/] Leaving Vates.")
                break
            if cmd == "/help":
                _print_help(console)
                continue
            if cmd == "/clear":
                conv = rt.storage.create_conversation(
                    title="Terminal Dialogue",
                    model_id=loaded_meta["id"],
                    system_prompt=conv.get("system_prompt") or default_sys,
                )
                turn_idx = 0
                console.print("[#9D5BB2]Started a fresh dialogue.[/]")
                continue
            if cmd == "/model":
                models = rt.storage.list_models()
                if not arg:
                    tbl = Table(title="Installed Models", border_style="#9D5BB2")
                    tbl.add_column("ID", style="bold #E0B84C")
                    tbl.add_column("Name")
                    tbl.add_column("Quant")
                    tbl.add_column("Active")
                    for m in models:
                        active_mark = "●" if m["id"] == loaded_meta["id"] else ""
                        tbl.add_row(m["id"], m["name"], m.get("quant", "GGUF"), active_mark)
                    console.print(tbl)
                    continue
                match = next(
                    (m for m in models if arg in {m["id"], m["name"], m["filename"]}),
                    None,
                )
                if not match:
                    console.print(f"[red]Model '{arg}' not found among installed models.[/]")
                    continue
                console.print(f"[dim]Loading {match['name']}...[/]")
                loaded_meta = await rt.ensure_model_loaded(match["id"])
                rt.storage.update_conversation(conv["id"], {"model_id": loaded_meta["id"]})
                console.print(f"[bold #E0B84C]Switched to {loaded_meta['name']}[/]")
                continue
            if cmd == "/system":
                if not arg:
                    console.print(Panel(conv.get("system_prompt") or default_sys, title="System Prompt", border_style="#9D5BB2"))
                    continue
                presets = rt.storage.list_presets()
                preset_match = next((p for p in presets if p["name"].lower() == arg.lower()), None)
                new_sys = preset_match["system_prompt"] if preset_match else arg
                conv = rt.storage.update_conversation(conv["id"], {"system_prompt": new_sys})
                console.print(f"[#E0B84C]System prompt updated{' (' + preset_match['name'] + ')' if preset_match else ''}.[/]")
                continue
            if cmd == "/params":
                if not arg:
                    console.print(Panel(str(params.model_dump()), title="Generation Parameters", border_style="#9D5BB2"))
                    continue
                for token in arg.split():
                    if "=" in token:
                        k, v = token.split("=", 1)
                        if hasattr(params, k):
                            cur = getattr(params, k)
                            with contextlib.suppress(ValueError):
                                setattr(params, k, int(v) if isinstance(cur, int) else float(v))
                console.print(f"[#E0B84C]Updated params:[/] {params.model_dump()}")
                continue
            if cmd == "/rag":
                if arg.lower() in {"on", "true", "1"}:
                    use_rag = True
                elif arg.lower() in {"off", "false", "0"}:
                    use_rag = False
                else:
                    use_rag = not use_rag
                docs = rt.storage.list_rag_documents()
                console.print(f"[#E0B84C]Local RAG {'enabled' if use_rag else 'disabled'}[/] ({len(docs)} indexed docs).")
                continue
            if cmd == "/save":
                fmt = "json" if arg.endswith(".json") else "markdown"
                out_text = rt.storage.export_conversation(conv["id"], fmt=fmt)
                dest = Path(arg or f"vates-{conv['id']}.md").expanduser()
                dest.write_text(out_text, encoding="utf-8")
                console.print(f"[green]Saved conversation to {dest}[/]")
                continue
            if cmd == "/load":
                if not arg:
                    convs = rt.storage.list_conversations()[:10]
                    tbl = Table(title="Recent Conversations", border_style="#9D5BB2")
                    tbl.add_column("ID", style="bold #E0B84C")
                    tbl.add_column("Title")
                    for c in convs:
                        tbl.add_row(c["id"], c["title"])
                    console.print(tbl)
                    continue
                loaded_conv = rt.storage.get_conversation(arg)
                if not loaded_conv:
                    console.print(f"[red]Conversation '{arg}' not found.[/]")
                    continue
                conv = loaded_conv
                console.print(f"[green]Loaded '{conv['title']}' ({len(conv['messages'])} messages).[/]")
                continue
            if cmd == "/stats":
                info = rt.backends.current_model()
                console.print(
                    Panel(
                        f"Model: {info.name if info else 'None'}\n"
                        f"Backend: {info.backend if info else '-'}\n"
                        f"RSS Memory: {info.rss_mb if info else 0} MB\n"
                        f"Last Run: {last_stats or 'n/a'}",
                        title="Vates Telemetry",
                        border_style="#E0B84C",
                    )
                )
                continue

            console.print(f"[red]Unknown command '{cmd}'. Type /help for available commands.[/]")
            continue

        # Regular user prompt -> stream local inference
        rt.storage.add_message(conv["id"], "user", user_input)
        conv = rt.storage.get_conversation(conv["id"]) or conv
        backend = rt.backends.active_backend()
        if backend is None:
            loaded_meta = await rt.ensure_model_loaded(loaded_meta["id"])
            backend = rt.backends.active_backend()
        assert backend is not None

        sys_prompt = conv.get("system_prompt") or default_sys
        if use_rag:
            hits = rt.rag.retrieve(user_input, top_k=3)
            if hits:
                ctx = "\n\n".join(f"[{i + 1}] ({h['filename']}): {h['excerpt']}" for i, h in enumerate(hits))
                sys_prompt = f"{sys_prompt}\n\nLocal Document Context:\n{ctx}"

        messages = [ChatMessage(role="system", content=sys_prompt)]
        for m in conv.get("messages", []):
            messages.append(ChatMessage(role=m["role"], content=m["content"]))

        collected: list[str] = []
        started = time.perf_counter()
        cancel_ev = asyncio.Event()

        with Live(Markdown("Thinking…"), console=console, refresh_per_second=12) as live:
            try:
                async for chunk in backend.generate_stream(messages, params, cancel_event=cancel_ev):
                    if chunk.delta:
                        collected.append(chunk.delta)
                        live.update(
                            Panel(
                                Markdown("".join(collected)),
                                title=f"[bold #E0B84C]Vates · {loaded_meta['name']}[/]",
                                subtitle=f"[dim]{chunk.completion_tokens} tok · {chunk.tokens_per_second} tok/s[/]",
                                border_style="#9D5BB2",
                            )
                        )
                    if chunk.done:
                        last_stats = {
                            "tokens": chunk.completion_tokens,
                            "tps": chunk.tokens_per_second,
                            "ttft_ms": chunk.ttft_ms,
                            "elapsed_s": round(time.perf_counter() - started, 2),
                        }
            except KeyboardInterrupt:
                cancel_ev.set()
                console.print("\n[yellow]Generation stopped.[/]")

        reply = "".join(collected)
        if reply:
            rt.storage.add_message(
                conv["id"], "assistant", reply, model_id=loaded_meta["id"], stats=last_stats
            )
            turn_idx += 1
