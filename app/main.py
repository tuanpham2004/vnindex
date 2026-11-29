"""FastAPI application: JSON API under /api, server-rendered pages, vendored static assets."""
import os

os.environ.setdefault("KERAS_BACKEND", "torch")  # must precede any keras import

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.data_routes import router as data_router
from app.api.routes import ApiError, router as api_router
from app.api.state import state
from app.config import ROOT
from app.web.pages import render_error, router as page_router

log = logging.getLogger("vnrisk")


def _import_backend():
    # Import keras/torch fully before serving: scipy inspects sys.modules["torch"], and a
    # half-imported torch module (from the loader thread) would break concurrent requests.
    import keras  # noqa: F401


@asynccontextmanager
async def lifespan(app: FastAPI):
    await asyncio.to_thread(_import_backend)
    state.start()  # load models in the background; /api/health reports readiness
    yield
    await asyncio.to_thread(state.join)


def _is_api(request: Request) -> bool:
    return request.url.path.startswith("/api")


def create_app() -> FastAPI:
    app = FastAPI(title="VN-Risk AI", version="1.0", lifespan=lifespan, docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")
    app.mount("/static", StaticFiles(directory=ROOT / "app" / "static"), name="static")
    app.include_router(api_router)
    app.include_router(data_router)
    app.include_router(page_router)

    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        return JSONResponse({"error": exc.message}, status_code=exc.status)

    @app.exception_handler(ValueError)
    async def value_error(request: Request, exc: ValueError):
        # Service-layer validation messages are already user-facing Vietnamese text.
        return JSONResponse({"error": str(exc)}, status_code=422)

    @app.exception_handler(RuntimeError)
    async def runtime_error(request: Request, exc: RuntimeError):
        return JSONResponse({"error": str(exc)}, status_code=503)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        fields = ", ".join(str(e.get("loc", ["?"])[-1]) for e in exc.errors())
        return JSONResponse({"error": f"Tham số không hợp lệ: {fields}."}, status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        if _is_api(request):
            message = "Không tìm thấy." if exc.status_code == 404 else "Yêu cầu không hợp lệ."
            return JSONResponse({"error": message}, status_code=exc.status_code)
        return render_error(request, exc.status_code)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception):
        log.exception("Unhandled error on %s", request.url.path)
        return JSONResponse({"error": "Đã xảy ra lỗi ngoài dự kiến. Vui lòng thử lại."}, status_code=500)

    return app


app = create_app()
