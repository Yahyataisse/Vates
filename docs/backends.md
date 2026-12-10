# Adding a New Inference Backend

Vates defines a clean abstract base class `InferenceBackend` in `vates/core/backends/base.py`.

## Steps

1. Create a new file in `vates/core/backends/`, e.g. `vates/core/backends/mlx_backend.py`.
2. Subclass `InferenceBackend` and implement:
   - `status(self, hardware: HardwareProfile) -> BackendStatus`
   - `async def load(...) -> LoadedModelInfo`
   - `async def unload(self) -> None`
   - `def current_model(self) -> LoadedModelInfo | None`
   - `async def generate_stream(self, messages, params, cancel_event=None) -> AsyncIterator[StreamChunk]`
3. Register your backend in `BackendRegistry.__init__` (`vates/core/backends/registry.py`) or call `runtime.backends.register(MyBackend())`.
4. Update `select_backend` priority rules if your backend targets a specific accelerator (such as Apple Metal / MLX or vLLM).
