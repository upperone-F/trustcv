from fastapi import FastAPI

from app.api.routes import corrections, credentials, evidence, reviews, templates
from app.core.config import get_settings
from app.core.http import install_http_conventions


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.api_title,
        version="1.0.0",
        openapi_url="/api/openapi.json",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
    )
    install_http_conventions(app)
    for router in (
        templates.router,
        credentials.router,
        evidence.router,
        reviews.router,
        corrections.router,
    ):
        app.include_router(router, prefix="/api/v1")

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok", "module": "backend-b"}

    return app


app = create_app()

