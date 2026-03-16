"""FastAPI application factory."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.templating import Jinja2Templates

from tiklab_agent.config import AgentSettings
from tiklab_agent.review.router import router as review_router
from tiklab_agent.store.sqlite import get_connection, init_schema

TEMPLATES_DIR = Path(__file__).resolve().parent / "review" / "templates"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: init schema. Shutdown: close connection."""
    settings: AgentSettings = app.state.settings
    conn = await get_connection(settings.db_path)
    await init_schema(conn)
    app.state.db = conn
    yield
    await conn.close()


def create_app(settings: AgentSettings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    app_settings = settings or AgentSettings()
    app = FastAPI(title="TikLabAgent", lifespan=lifespan)
    app.state.settings = app_settings

    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    app.state.templates = templates

    app.include_router(review_router)

    return app
