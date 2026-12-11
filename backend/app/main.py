"""Relevo HR - FastAPI application entry point."""

import logging
import asyncio
from contextlib import suppress
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from .config import settings, demo_context
from .database import Base, SessionLocal, engine
from .models import User
from .routers import auth, core, leave, processes, automation, demo, workspace, knowledge
from .services.processes import ProcessError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("relevo")

@asynccontextmanager
async def lifespan(_app: FastAPI):
    startup()
    from .services.automation import worker
    task = asyncio.create_task(worker()) if settings.worker_enabled else None
    from .services.backups import backup_worker
    backup_task = asyncio.create_task(backup_worker()) if settings.backup_enabled else None
    try:
        yield
    finally:
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        if backup_task:
            backup_task.cancel()
            with suppress(asyncio.CancelledError):
                await backup_task


app = FastAPI(title="Relevo HR API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type", "X-Relevo-Lang", "X-Relevo-Demo"],
)


@app.middleware("http")
async def demo_runtime(request: Request, call_next):
    from .security import decode_token
    auth = request.headers.get("Authorization", "")
    payload = decode_token(auth[7:]) if auth.lower().startswith("bearer ") else None
    flag = demo_context.set(bool(request.headers.get("X-Relevo-Demo") or (payload or {}).get("sandbox")))
    try:
        return await call_next(request)
    finally:
        demo_context.reset(flag)


@app.exception_handler(ProcessError)
async def process_error_handler(_request: Request, exc: ProcessError):
    return JSONResponse(status_code=exc.status, content={"detail": exc.code})


@app.exception_handler(RequestValidationError)
async def validation_handler(_request: Request, exc: RequestValidationError):
    errors = []
    for err in exc.errors():
        field = ".".join(str(p) for p in err.get("loc", []) if p not in ("body", "query"))
        msg = str(err.get("msg", ""))
        code = msg.split(", ", 1)[1] if msg.startswith("Value error, ") else None
        errors.append({"field": field, "code": code or f"validation.{err.get('type', 'invalid')}", "message": msg})
    return JSONResponse(status_code=422, content={"detail": "validation.failed", "errors": errors})


@app.exception_handler(Exception)
async def unhandled_handler(_request: Request, exc: Exception):
    log.exception("Unhandled error: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "server.error"})


def startup() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        empty = db.scalar(select(User.id).limit(1)) is None
    if empty:
        from .seed import reset_and_seed

        reset_and_seed()
        log.info("Database was empty: demo data created.")
    if settings.secret_key_is_default:
        log.warning("SECRET_KEY is not set: using a random key, sessions end when the server restarts.")
    log.info("AI mode: %s", "live (%s)" % settings.ai_model if settings.ai_live else "demo (simulated, no API calls)")


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/ready")
def ready():
    from sqlalchemy import text
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1 FROM users LIMIT 1"))
        return {"status": "ready"}
    except Exception:
        return JSONResponse(status_code=503, content={"status": "unavailable"})


for r in (auth.router, core.router, leave.router, processes.router, automation.router, demo.router, workspace.router, knowledge.router):
    app.include_router(r)


# Serve the built frontend (npm run build) from the same origin, with SPA fallback.
dist = settings.frontend_dist
if (dist / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "not_found"})
        candidate = (dist / full_path).resolve()
        if full_path and candidate.is_file() and dist.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(dist / "index.html")
