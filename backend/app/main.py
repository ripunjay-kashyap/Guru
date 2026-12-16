import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal, migrate
from app.errors import AppError
from app.gemini.client import GeminiError
from app.models import Misconception
from app.routers import assignments, auth, classes, speech, worksheets
from app.taxonomy import MISCONCEPTIONS
from app.tutor.jobs import recover_interrupted

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("alembic").setLevel(logging.WARNING)
log = logging.getLogger("guru")


def seed_misconceptions(db: Session) -> None:
    for slug, (name_en, name_hi, about_en, about_hi) in MISCONCEPTIONS.items():
        db.merge(
            Misconception(
                slug=slug,
                name={"en": name_en, "hi": name_hi},
                description={"en": about_en, "hi": about_hi},
                builtin=True,
            )
        )
    db.commit()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    migrate()
    with SessionLocal() as db:
        seed_misconceptions(db)
    recover_interrupted()
    keys = len(get_settings().gemini_keys)
    log.info("ready with %d Gemini key(s)", keys)
    if keys == 0:
        log.warning("GEMINI_API_KEY is not set, so photos and working cannot be checked")
    yield


app = FastAPI(title="Guru", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)


@app.middleware("http")
async def protect(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    # The session cookie is SameSite=Lax. Checking Origin as well stops other sites from making changes.
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin:
        same_host = origin.split("://", 1)[-1] == request.headers.get("host")
        if not same_host and not get_settings().origin_allowed(origin):
            return _error(AppError(403, "bad_origin", "This request came from a site that is not allowed."))
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


_settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_settings.exact_origins,
    allow_origin_regex=_settings.origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _error(error: AppError) -> JSONResponse:
    headers = {"Retry-After": str(error.details["retry_after"])} if "retry_after" in error.details else None
    body = {"code": error.code, "message": error.message, "details": error.details}
    return JSONResponse(body, status_code=error.status, headers=headers)


@app.exception_handler(AppError)
async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
    return _error(exc)


@app.exception_handler(GeminiError)
async def handle_gemini_error(_: Request, exc: GeminiError) -> JSONResponse:
    log.warning("gemini call failed: %s", exc)
    return _error(AppError(503, "ai_busy", "The tutor is very busy right now. Please try again in a minute."))


@app.exception_handler(RequestValidationError)
async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    fields = sorted({str(error["loc"][-1]) for error in exc.errors()})
    return _error(AppError(422, "invalid", "Some details are missing or not valid.", fields=fields))


@app.exception_handler(Exception)
async def handle_unexpected_error(_: Request, exc: Exception) -> JSONResponse:
    log.error("unexpected error", exc_info=exc)
    return _error(AppError(500, "internal", "Something went wrong on our side. Please try again."))


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(auth.router)
app.include_router(worksheets.router)
app.include_router(classes.router)
app.include_router(assignments.router)
app.include_router(speech.router)


_dist = get_settings().frontend_dist
if (_dist / "index.html").exists():
    # In production one process serves both. During development Vite serves the client and proxies /api here.
    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def client(path: str) -> FileResponse:
        if path.startswith("api/"):
            raise AppError(404, "not_found", "There is nothing at this address.")
        file = (_dist / path).resolve()
        inside = file.is_relative_to(_dist.resolve()) and file.is_file()
        return FileResponse(file if path and inside else _dist / "index.html")
