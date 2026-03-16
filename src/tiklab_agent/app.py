"""FastAPI application factory."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.templating import Jinja2Templates

from tiklab_agent.config import AgentSettings
from tiklab_agent.log import configure_logging, get_logger
from tiklab_agent.review.router import router as review_router
from tiklab_agent.store.sqlite import get_connection, init_schema

logger = get_logger("app")

TEMPLATES_DIR = Path(__file__).resolve().parent / "review" / "templates"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: init schema. Shutdown: close connection."""
    settings: AgentSettings = app.state.settings
    configure_logging(use_json=not settings.debug)
    logger.info("startup", extra={"db_path": settings.db_path})
    conn = await get_connection(settings.db_path)
    await init_schema(conn)
    app.state.db = conn
    logger.info("schema_initialized")
    yield
    await conn.close()
    logger.info("shutdown")


def create_app(settings: AgentSettings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    app_settings = settings or AgentSettings()
    app = FastAPI(title="TikLabAgent", lifespan=lifespan)
    app.state.settings = app_settings

    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    app.state.templates = templates

    app.include_router(review_router)

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        from fastapi.responses import JSONResponse

        detail = exc.detail
        if isinstance(detail, dict):
            detail = detail.get("detail", str(detail))
        detail_str = str(detail)
        templates = getattr(request.app.state, "templates", None)
        accept = request.headers.get("accept", "")
        if templates and "text/html" in accept and 400 <= exc.status_code < 500:
            return templates.TemplateResponse(
                "error.html",
                {
                    "request": request,
                    "status_code": exc.status_code,
                    "detail": detail_str,
                },
            )
        return JSONResponse(status_code=exc.status_code, content={"detail": detail_str})

    return app
