# Developing Local Plugins

Vates includes a local tool/plugin manager in `vates/core/plugins.py`.

## Built-in Plugins

- `calculator`: Safe AST arithmetic and math expression evaluator.
- `code_runner`: Sandboxed Python snippet executor (isolated temp directory, restricted AST, 4s timeout).
- `file_reader`: Reads UTF-8 text files strictly within `~/.vates/rag_docs`.
- `web_search`: Optional DuckDuckGo instant summary lookup (disabled by default for offline sovereignty).

## Adding a Custom Plugin

Register a `PluginTool` instance in `PluginManager.__init__`:

```python
self.tools["my_tool"] = PluginTool(
    name="my_tool",
    description="Describe what your local tool does.",
    enabled_by_default=True,
    requires_network=False,
    runner=my_handler,
)
```

Ensure any filesystem or execution tool validates paths, enforces timeouts, and respects `ConfigManager.settings` privacy flags.
