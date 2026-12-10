"""Tests for SQLite storage, branching, local RAG, and sandboxed plugins."""

from pathlib import Path

import pytest

from vates.core.config import ConfigManager
from vates.core.plugins import PluginManager
from vates.core.rag import LocalRAGEngine
from vates.core.storage import StorageManager


def test_storage_conversations_branching_and_export(tmp_path: Path) -> None:
    cfg = ConfigManager(home=tmp_path)
    st = StorageManager(cfg)

    c1 = st.create_conversation(title="Senatus", system_prompt="Be stoic.")
    m1 = st.add_message(c1["id"], "user", "What is virtue?")
    st.add_message(c1["id"], "assistant", "Wisdom, courage, justice, and temperance.")
    st.add_message(c1["id"], "user", "Explain courage.")

    branched = st.branch_conversation(c1["id"], up_to_message_id=m1["id"])
    assert len(branched["messages"]) == 1
    assert branched["branch_parent_id"] == c1["id"]

    md = st.export_conversation(c1["id"], fmt="markdown")
    assert "# Senatus" in md
    assert "What is virtue?" in md
    st.close()


def test_local_rag_ingest_and_retrieve(tmp_path: Path) -> None:
    cfg = ConfigManager(home=tmp_path)
    st = StorageManager(cfg)
    rag = LocalRAGEngine(st)

    doc = rag.ingest_bytes(
        "rome_notes.md",
        b"# Roman Architecture\nThe Pantheon features an unreinforced concrete dome and an oculus.\n\n"
        b"# Stoicism\nMarcus Aurelius wrote Meditations while on campaign.",
    )
    assert doc["chunk_count"] >= 1

    hits = rag.retrieve("Pantheon concrete dome oculus", top_k=2)
    assert len(hits) >= 1
    assert hits[0]["filename"] == "rome_notes.md"
    assert "Pantheon" in hits[0]["excerpt"]
    st.close()


def test_plugins_sandbox_security(tmp_path: Path) -> None:
    cfg = ConfigManager(home=tmp_path)
    pm = PluginManager(cfg)

    assert pm.run("calculator", "sqrt(144) + 2**5") == "44"
    assert pm.run("code_runner", "print(sum(range(1, 6)))") == "15"

    with pytest.raises(ValueError, match="blocked in sandbox"):
        pm.run("code_runner", "import os\nprint(os.listdir('.'))")

    with pytest.raises(PermissionError, match="offline"):
        pm.run("web_search", "latest news")
