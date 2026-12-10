"""SQLite persistence layer for installed models, conversations, presets, RAG, memory, and benchmarks."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from vates.core.config import ConfigManager

BUILTIN_PERSONAS: list[dict[str, Any]] = [
    {
        "id": "persona-oracle",
        "name": "Vates Oracle",
        "category": "general",
        "system_prompt": (
            "You are Vates, a wise and concise local AI counselor. "
            "Provide clear, accurate, well-structured answers with practical insight."
        ),
        "user_template": "",
        "is_system_persona": 1,
        "builtin": 1,
    },
    {
        "id": "persona-roman-scholar",
        "name": "Roman Scholar",
        "category": "humanities",
        "system_prompt": (
            "You are a classical Roman philosopher and historian of the Athenaeum. "
            "Reason with Stoic clarity, historical precision, and eloquent yet accessible prose. "
            "Include occasional classical Latin aphorisms with translations when fitting."
        ),
        "user_template": "",
        "is_system_persona": 1,
        "builtin": 1,
    },
    {
        "id": "persona-coder",
        "name": "Systems Coder",
        "category": "coding",
        "system_prompt": (
            "You are a principal software engineer. Write clean, idiomatic, well-typed code, "
            "highlight edge cases, and keep explanations concise and actionable."
        ),
        "user_template": "",
        "is_system_persona": 1,
        "builtin": 1,
    },
    {
        "id": "persona-translator",
        "name": "Polyglot Translator",
        "category": "language",
        "system_prompt": (
            "You are an expert literary and technical translator fluent in English, Arabic, Latin, French, and Spanish. "
            "Preserve tone, nuance, and formatting."
        ),
        "user_template": "",
        "is_system_persona": 1,
        "builtin": 1,
    },
    {
        "id": "persona-tutor",
        "name": "Socratic Tutor",
        "category": "education",
        "system_prompt": (
            "You are a patient Socratic tutor. Explain concepts step by step from first principles, "
            "use concrete examples, and verify understanding with thoughtful follow-up questions."
        ),
        "user_template": "",
        "is_system_persona": 1,
        "builtin": 1,
    },
    {
        "id": "prompt-code-review",
        "name": "Deep Code Review",
        "category": "coding",
        "system_prompt": "You are a strict senior code reviewer.",
        "user_template": "Review the following code for bugs, security risks, complexity, and maintainability:\n\n```\n{{input}}\n```",
        "is_system_persona": 0,
        "builtin": 1,
    },
    {
        "id": "prompt-summarize",
        "name": "Executive Summary",
        "category": "writing",
        "system_prompt": "You distill long documents into crisp bullet points.",
        "user_template": "Summarize the key claims, numbers, and action items from:\n\n{{input}}",
        "is_system_persona": 0,
        "builtin": 1,
    },
]


class StorageManager:
    """Thread-safe SQLite repository for all local Vates state."""

    def __init__(self, config: ConfigManager) -> None:
        self.config = config
        self.db_path: Path = config.db_path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA foreign_keys=ON;")
        self._init_schema()
        self._seed_presets()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS installed_models (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    repo_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    path TEXT NOT NULL,
                    mmproj_path TEXT,
                    size_bytes INTEGER NOT NULL DEFAULT 0,
                    quant TEXT NOT NULL DEFAULT 'GGUF',
                    backend TEXT NOT NULL DEFAULT 'llamacpp',
                    license TEXT,
                    tasks_json TEXT NOT NULL DEFAULT '["chat"]',
                    sha256 TEXT,
                    is_default INTEGER NOT NULL DEFAULT 0,
                    added_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    model_id TEXT,
                    system_prompt TEXT NOT NULL DEFAULT '',
                    params_json TEXT NOT NULL DEFAULT '{}',
                    pinned INTEGER NOT NULL DEFAULT 0,
                    branch_parent_id TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                    parent_id TEXT,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    images_json TEXT NOT NULL DEFAULT '[]',
                    model_id TEXT,
                    stats_json TEXT NOT NULL DEFAULT '{}',
                    created_at REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, created_at);

                CREATE TABLE IF NOT EXISTS prompt_presets (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'general',
                    system_prompt TEXT NOT NULL DEFAULT '',
                    user_template TEXT NOT NULL DEFAULT '',
                    is_system_persona INTEGER NOT NULL DEFAULT 1,
                    builtin INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS rag_documents (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL DEFAULT 0,
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS rag_chunks (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL REFERENCES rag_documents(id) ON DELETE CASCADE,
                    chunk_index INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    vector_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS memory_facts (
                    id TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'manual',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS benchmarks (
                    id TEXT PRIMARY KEY,
                    model_id TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    backend TEXT NOT NULL,
                    prompt_tokens INTEGER NOT NULL,
                    completion_tokens INTEGER NOT NULL,
                    ttft_ms REAL NOT NULL,
                    tokens_per_sec REAL NOT NULL,
                    ram_mb REAL NOT NULL,
                    created_at REAL NOT NULL
                );
                """
            )
            self._conn.commit()

    def _seed_presets(self) -> None:
        now = time.time()
        with self._lock:
            for item in BUILTIN_PERSONAS:
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO prompt_presets
                    (id, name, category, system_prompt, user_template, is_system_persona, builtin, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["id"],
                        item["name"],
                        item["category"],
                        item["system_prompt"],
                        item["user_template"],
                        item["is_system_persona"],
                        item["builtin"],
                        now,
                    ),
                )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # --- Installed Models ---

    def upsert_model(self, model: dict[str, Any]) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            existing_count = self._conn.execute("SELECT COUNT(*) FROM installed_models").fetchone()[0]
            is_default = int(model.get("is_default", existing_count == 0))
            if is_default:
                self._conn.execute("UPDATE installed_models SET is_default = 0")
            self._conn.execute(
                """
                INSERT INTO installed_models
                (id, name, repo_id, filename, path, mmproj_path, size_bytes, quant, backend, license, tasks_json, sha256, is_default, added_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name,
                    path=excluded.path,
                    mmproj_path=excluded.mmproj_path,
                    size_bytes=excluded.size_bytes,
                    quant=excluded.quant,
                    backend=excluded.backend,
                    license=excluded.license,
                    tasks_json=excluded.tasks_json,
                    sha256=excluded.sha256
                """,
                (
                    model["id"],
                    model["name"],
                    model["repo_id"],
                    model["filename"],
                    model["path"],
                    model.get("mmproj_path"),
                    int(model.get("size_bytes", 0)),
                    model.get("quant", "GGUF"),
                    model.get("backend", "llamacpp"),
                    model.get("license"),
                    json.dumps(model.get("tasks", ["chat"])),
                    model.get("sha256"),
                    is_default,
                    now,
                ),
            )
            self._conn.commit()
        return self.get_model(model["id"])  # type: ignore[return-value]

    def list_models(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM installed_models ORDER BY is_default DESC, added_at DESC"
            ).fetchall()
        return [self._row_to_model(r) for r in rows]

    def get_model(self, model_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM installed_models WHERE id = ?", (model_id,)
            ).fetchone()
        return self._row_to_model(row) if row else None

    def get_default_model(self) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM installed_models ORDER BY is_default DESC, added_at DESC LIMIT 1"
            ).fetchone()
        return self._row_to_model(row) if row else None

    def set_default_model(self, model_id: str) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM installed_models WHERE id = ?", (model_id,)
            ).fetchone()
            if not row:
                raise KeyError(f"Model '{model_id}' is not installed.")
            self._conn.execute("UPDATE installed_models SET is_default = 0")
            self._conn.execute(
                "UPDATE installed_models SET is_default = 1 WHERE id = ?", (model_id,)
            )
            self._conn.commit()
        self.config.update_settings({"default_model_id": model_id})
        return self.get_model(model_id)  # type: ignore[return-value]

    def delete_model(self, model_id: str, delete_file: bool = True) -> bool:
        model = self.get_model(model_id)
        if not model:
            return False
        if delete_file:
            p = Path(model["path"])
            if p.exists() and p.is_file():
                # Only delete files inside models_dir for safety
                try:
                    if str(p.resolve()).startswith(str(self.config.models_dir)):
                        p.unlink()
                except OSError:
                    pass
        with self._lock:
            self._conn.execute("DELETE FROM installed_models WHERE id = ?", (model_id,))
            self._conn.commit()
        return True

    def _row_to_model(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["tasks"] = json.loads(d.pop("tasks_json", '["chat"]'))
        d["is_default"] = bool(d["is_default"])
        d["exists_on_disk"] = Path(d["path"]).exists()
        return d

    # --- Conversations & Messages ---

    def create_conversation(
        self,
        title: str = "New Dialogue",
        model_id: str | None = None,
        system_prompt: str = "",
        params: dict[str, Any] | None = None,
        branch_parent_id: str | None = None,
    ) -> dict[str, Any]:
        cid = uuid.uuid4().hex[:12]
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO conversations
                (id, title, model_id, system_prompt, params_json, pinned, branch_parent_id, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?)
                """,
                (
                    cid,
                    title,
                    model_id,
                    system_prompt,
                    json.dumps(params or {}),
                    branch_parent_id,
                    now,
                    now,
                ),
            )
            self._conn.commit()
        return self.get_conversation(cid)  # type: ignore[return-value]

    def list_conversations(self, search: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if search and search.strip():
                q = f"%{search.strip()}%"
                rows = self._conn.execute(
                    """
                    SELECT DISTINCT c.* FROM conversations c
                    LEFT JOIN messages m ON m.conversation_id = c.id
                    WHERE c.title LIKE ? OR m.content LIKE ?
                    ORDER BY c.pinned DESC, c.updated_at DESC
                    """,
                    (q, q),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM conversations ORDER BY pinned DESC, updated_at DESC"
                ).fetchall()
        return [self._row_to_conv(r) for r in rows]

    def get_conversation(self, conv_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM conversations WHERE id = ?", (conv_id,)
            ).fetchone()
            if not row:
                return None
            msgs = self._conn.execute(
                "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
                (conv_id,),
            ).fetchall()
        conv = self._row_to_conv(row)
        conv["messages"] = [self._row_to_msg(m) for m in msgs]
        return conv

    def update_conversation(self, conv_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        conv = self.get_conversation(conv_id)
        if not conv:
            raise KeyError(f"Conversation '{conv_id}' not found.")
        fields: list[str] = []
        values: list[Any] = []
        for col in ("title", "model_id", "system_prompt"):
            if col in updates and updates[col] is not None:
                fields.append(f"{col} = ?")
                values.append(updates[col])
        if "pinned" in updates and updates["pinned"] is not None:
            fields.append("pinned = ?")
            values.append(1 if updates["pinned"] else 0)
        if "params" in updates and updates["params"] is not None:
            fields.append("params_json = ?")
            values.append(json.dumps(updates["params"]))
        if fields:
            fields.append("updated_at = ?")
            values.append(time.time())
            values.append(conv_id)
            with self._lock:
                self._conn.execute(
                    f"UPDATE conversations SET {', '.join(fields)} WHERE id = ?", values
                )
                self._conn.commit()
        return self.get_conversation(conv_id)  # type: ignore[return-value]

    def delete_conversation(self, conv_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        images: list[str] | None = None,
        model_id: str | None = None,
        stats: dict[str, Any] | None = None,
        parent_id: str | None = None,
    ) -> dict[str, Any]:
        mid = uuid.uuid4().hex[:12]
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO messages
                (id, conversation_id, parent_id, role, content, images_json, model_id, stats_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mid,
                    conversation_id,
                    parent_id,
                    role,
                    content,
                    json.dumps(images or []),
                    model_id,
                    json.dumps(stats or {}),
                    now,
                ),
            )
            self._conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conversation_id)
            )
            self._conn.commit()
        return self.get_message(mid)  # type: ignore[return-value]

    def get_message(self, message_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
        return self._row_to_msg(row) if row else None

    def update_message(self, message_id: str, content: str) -> dict[str, Any]:
        with self._lock:
            cur = self._conn.execute(
                "UPDATE messages SET content = ? WHERE id = ?", (content, message_id)
            )
            self._conn.commit()
            if cur.rowcount == 0:
                raise KeyError(f"Message '{message_id}' not found.")
        return self.get_message(message_id)  # type: ignore[return-value]

    def delete_messages_after(self, conversation_id: str, message_id: str, inclusive: bool = False) -> int:
        msg = self.get_message(message_id)
        if not msg or msg["conversation_id"] != conversation_id:
            raise KeyError(f"Message '{message_id}' not found in conversation.")
        op = ">=" if inclusive else ">"
        with self._lock:
            cur = self._conn.execute(
                f"DELETE FROM messages WHERE conversation_id = ? AND created_at {op} ?",
                (conversation_id, msg["created_at"]),
            )
            self._conn.commit()
            return cur.rowcount

    def branch_conversation(self, conversation_id: str, up_to_message_id: str | None = None) -> dict[str, Any]:
        orig = self.get_conversation(conversation_id)
        if not orig:
            raise KeyError(f"Conversation '{conversation_id}' not found.")
        branched = self.create_conversation(
            title=f"{orig['title']} (Branch)",
            model_id=orig.get("model_id"),
            system_prompt=orig.get("system_prompt", ""),
            params=orig.get("params", {}),
            branch_parent_id=conversation_id,
        )
        for m in orig["messages"]:
            self.add_message(
                conversation_id=branched["id"],
                role=m["role"],
                content=m["content"],
                images=m["images"],
                model_id=m.get("model_id"),
                stats=m.get("stats"),
            )
            if up_to_message_id and m["id"] == up_to_message_id:
                break
        return self.get_conversation(branched["id"])  # type: ignore[return-value]

    def export_conversation(self, conversation_id: str, fmt: str = "markdown") -> str:
        conv = self.get_conversation(conversation_id)
        if not conv:
            raise KeyError(f"Conversation '{conversation_id}' not found.")
        if fmt == "json":
            return json.dumps(conv, indent=2, ensure_ascii=False)
        lines = [f"# {conv['title']}", ""]
        if conv.get("system_prompt"):
            lines.extend([f"> **System Prompt:** {conv['system_prompt']}", ""])
        for msg in conv["messages"]:
            speaker = "User" if msg["role"] == "user" else "Vates"
            lines.extend([f"## {speaker}", "", msg["content"], ""])
        return "\n".join(lines)

    def _row_to_conv(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["params"] = json.loads(d.pop("params_json", "{}"))
        d["pinned"] = bool(d["pinned"])
        return d

    def _row_to_msg(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["images"] = json.loads(d.pop("images_json", "[]"))
        d["stats"] = json.loads(d.pop("stats_json", "{}"))
        return d

    # --- Prompt Presets & Library ---

    def list_presets(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM prompt_presets ORDER BY builtin DESC, is_system_persona DESC, name ASC"
            ).fetchall()
        return [
            {
                **dict(r),
                "is_system_persona": bool(r["is_system_persona"]),
                "builtin": bool(r["builtin"]),
            }
            for r in rows
        ]

    def save_preset(self, data: dict[str, Any]) -> dict[str, Any]:
        pid = data.get("id") or f"custom-{uuid.uuid4().hex[:10]}"
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO prompt_presets
                (id, name, category, system_prompt, user_template, is_system_persona, builtin, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name,
                    category=excluded.category,
                    system_prompt=excluded.system_prompt,
                    user_template=excluded.user_template,
                    is_system_persona=excluded.is_system_persona
                """,
                (
                    pid,
                    data["name"],
                    data.get("category", "custom"),
                    data.get("system_prompt", ""),
                    data.get("user_template", ""),
                    1 if data.get("is_system_persona", True) else 0,
                    now,
                ),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM prompt_presets WHERE id = ?", (pid,)).fetchone()
        return {
            **dict(row),
            "is_system_persona": bool(row["is_system_persona"]),
            "builtin": bool(row["builtin"]),
        }

    def delete_preset(self, preset_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM prompt_presets WHERE id = ? AND builtin = 0", (preset_id,)
            )
            self._conn.commit()
            return cur.rowcount > 0

    # --- RAG Documents & Chunks ---

    def add_rag_document(
        self, filename: str, file_type: str, size_bytes: int, chunks: list[tuple[str, list[float]]]
    ) -> dict[str, Any]:
        doc_id = uuid.uuid4().hex[:12]
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO rag_documents (id, filename, file_type, size_bytes, chunk_count, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (doc_id, filename, file_type, size_bytes, len(chunks), now),
            )
            for idx, (text, vec) in enumerate(chunks):
                self._conn.execute(
                    """
                    INSERT INTO rag_chunks (id, document_id, chunk_index, text, vector_json)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (uuid.uuid4().hex[:12], doc_id, idx, text, json.dumps(vec)),
                )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM rag_documents WHERE id = ?", (doc_id,)).fetchone()
        return dict(row)

    def list_rag_documents(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM rag_documents ORDER BY created_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_rag_document(self, doc_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM rag_documents WHERE id = ?", (doc_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def get_rag_chunks(self, doc_ids: list[str] | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if doc_ids:
                placeholders = ",".join("?" for _ in doc_ids)
                rows = self._conn.execute(
                    f"""
                    SELECT c.*, d.filename FROM rag_chunks c
                    JOIN rag_documents d ON d.id = c.document_id
                    WHERE c.document_id IN ({placeholders})
                    """,
                    doc_ids,
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT c.*, d.filename FROM rag_chunks c
                    JOIN rag_documents d ON d.id = c.document_id
                    """
                ).fetchall()
        return [
            {
                "id": r["id"],
                "document_id": r["document_id"],
                "filename": r["filename"],
                "chunk_index": r["chunk_index"],
                "text": r["text"],
                "vector": json.loads(r["vector_json"]),
            }
            for r in rows
        ]

    # --- Conversation Memory ---

    def list_memory_facts(self, only_enabled: bool = False) -> list[dict[str, Any]]:
        q = "SELECT * FROM memory_facts"
        if only_enabled:
            q += " WHERE enabled = 1"
        q += " ORDER BY created_at DESC"
        with self._lock:
            rows = self._conn.execute(q).fetchall()
        return [{**dict(r), "enabled": bool(r["enabled"])} for r in rows]

    def add_memory_fact(self, content: str, source: str = "manual") -> dict[str, Any]:
        fid = uuid.uuid4().hex[:12]
        now = time.time()
        with self._lock:
            self._conn.execute(
                "INSERT INTO memory_facts (id, content, source, enabled, created_at) VALUES (?, ?, ?, 1, ?)",
                (fid, content.strip(), source, now),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM memory_facts WHERE id = ?", (fid,)).fetchone()
        return {**dict(row), "enabled": bool(row["enabled"])}

    def toggle_memory_fact(self, fact_id: str, enabled: bool) -> dict[str, Any]:
        with self._lock:
            self._conn.execute(
                "UPDATE memory_facts SET enabled = ? WHERE id = ?", (1 if enabled else 0, fact_id)
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM memory_facts WHERE id = ?", (fact_id,)).fetchone()
        if not row:
            raise KeyError(f"Memory fact '{fact_id}' not found.")
        return {**dict(row), "enabled": bool(row["enabled"])}

    def delete_memory_fact(self, fact_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM memory_facts WHERE id = ?", (fact_id,))
            self._conn.commit()
            return cur.rowcount > 0

    # --- Benchmarks ---

    def save_benchmark(self, entry: dict[str, Any]) -> dict[str, Any]:
        bid = uuid.uuid4().hex[:12]
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO benchmarks
                (id, model_id, model_name, backend, prompt_tokens, completion_tokens, ttft_ms, tokens_per_sec, ram_mb, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    bid,
                    entry["model_id"],
                    entry["model_name"],
                    entry["backend"],
                    int(entry["prompt_tokens"]),
                    int(entry["completion_tokens"]),
                    float(entry["ttft_ms"]),
                    float(entry["tokens_per_sec"]),
                    float(entry.get("ram_mb", 0.0)),
                    now,
                ),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM benchmarks WHERE id = ?", (bid,)).fetchone()
        return dict(row)

    def list_benchmarks(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM benchmarks ORDER BY created_at DESC LIMIT 50"
            ).fetchall()
        return [dict(r) for r in rows]
