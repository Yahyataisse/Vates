"""FastAPI application factory serving REST, SSE, OpenAI API, and built Web UI."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from vates import __app_name__, __version__
from vates.api import routes_chat, routes_models, routes_openai, routes_system
from vates.core.runtime import VatesRuntime

WEB_DIST_DIR = Path(__file__).resolve().parent.parent / "web_dist"


def create_app(runtime: VatesRuntime | None = None) -> FastAPI:
    """Create and configure the Vates FastAPI application."""
    own_runtime = runtime is None
    rt = runtime or VatesRuntime()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.runtime = rt
        yield
        await rt.backends.unload()
        if own_runtime:
            rt.close()

    app = FastAPI(
        title=f"{__app_name__} API",
        version=__version__,
        description="Local-first AI runtime and OpenAI-compatible API server.",
        lifespan=lifespan,
    )
    app.state.runtime = rt

    # Restrict CORS to localhost origins by default
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    app.include_router(routes_system.router)
    app.include_router(routes_models.router)
    app.include_router(routes_chat.router)
    app.include_router(routes_openai.router)

    if WEB_DIST_DIR.exists() and (WEB_DIST_DIR / "index.html").exists():
        assets_dir = WEB_DIST_DIR / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str):
            if full_path.startswith(("api/", "v1/")):
                return JSONResponse({"detail": "Not found"}, status_code=404)
            candidate = (WEB_DIST_DIR / full_path).resolve()
            if (
                full_path
                and str(candidate).startswith(str(WEB_DIST_DIR.resolve()))
                and candidate.is_file()
            ):
                return FileResponse(candidate)
            return FileResponse(WEB_DIST_DIR / "index.html")
    else:

        @app.get("/", include_in_schema=False)
        async def api_root():
            return {
                "app": __app_name__,
                "version": __version__,
                "message": "Vates API is running. Build the web UI (cd web && npm run build) to serve the Web UI here.",
            }

    return app
