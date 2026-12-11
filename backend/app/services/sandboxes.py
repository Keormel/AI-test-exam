"""Signed, expiring demo capabilities. Each visitor receives a separate SQLite file."""
import re
import secrets
import sqlite3
import threading
import time
import json
from contextlib import closing
from pathlib import Path

from fastapi import HTTPException, Request
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from ..config import settings
from ..security import decode_token, sign_payload

_lock = threading.Lock()
_template_ready = False


def root() -> Path:
    folder = settings.data_dir / "demo-sessions"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def sandbox_path(sandbox_id: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{40}", sandbox_id):
        raise HTTPException(401, "demo.expired")
    path = root() / f"{sandbox_id}.sqlite"
    metadata = path.with_suffix(".json")
    try:
        expired = time.time() > json.loads(metadata.read_text(encoding="utf-8"))["expires_at"]
    except (OSError, ValueError, KeyError):
        expired = True
    if not path.is_file() or expired:
        raise HTTPException(401, "demo.expired")
    return path


def create_session() -> dict:
    global _template_ready
    if not settings.demo_mode:
        raise HTTPException(403, "auth.demo_disabled")
    with _lock:
        folder = root()
        for path in folder.glob("*.sqlite"):
            try:
                expired = time.time() > json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))["expires_at"]
            except (OSError, ValueError, KeyError):
                expired = True
            if re.fullmatch(r"[a-f0-9]{40}\.sqlite", path.name) and expired:
                try:
                    path.unlink()
                    path.with_suffix(".json").unlink(missing_ok=True)
                except OSError:
                    pass
        if len(list(folder.glob("*.sqlite"))) >= settings.demo_session_limit:
            raise HTTPException(429, "demo.capacity")
        template = folder / "template.db"
        if not _template_ready or not template.exists():
            from ..seed import reset_and_seed
            eng = create_engine(f"sqlite:///{template.as_posix()}", poolclass=NullPool)
            try:
                reset_and_seed(eng, sessionmaker(bind=eng, expire_on_commit=False))
            finally:
                eng.dispose()
            _template_ready = True
        sandbox_id = secrets.token_hex(20)
        with closing(sqlite3.connect(template)) as source, closing(sqlite3.connect(folder / f"{sandbox_id}.sqlite")) as dest:
            source.backup(dest)
        expires = int(time.time()) + settings.demo_session_hours * 3600
        (folder / f"{sandbox_id}.json").write_text(json.dumps({"expires_at": expires}), encoding="utf-8")
        return {"demo_token": sign_payload({"purpose": "demo", "sandbox": sandbox_id, "exp": expires}),
                "expires_at": expires, "isolated": True}


def request_database(request: Request):
    from ..database import SessionLocal
    auth = request.headers.get("Authorization", "")
    user = decode_token(auth[7:]) if auth.lower().startswith("bearer ") else None
    capability = request.headers.get("X-Relevo-Demo")
    demo = decode_token(capability) if capability else None
    if capability and (not demo or demo.get("purpose") != "demo"):
        raise HTTPException(401, "demo.expired")
    sandbox_id = (user or {}).get("sandbox") or (demo or {}).get("sandbox")
    if demo and user and user.get("sandbox") != demo.get("sandbox"):
        raise HTTPException(401, "auth.invalid_token")
    if not sandbox_id:
        return SessionLocal, None, None
    if not settings.demo_mode:
        raise HTTPException(403, "auth.demo_disabled")
    path = sandbox_path(sandbox_id)
    eng = create_engine(f"sqlite:///{path.as_posix()}", connect_args={"check_same_thread": False}, poolclass=NullPool)
    from sqlalchemy import event
    @event.listens_for(eng, "connect")
    def foreign_keys(conn, _record):
        conn.execute("PRAGMA foreign_keys=ON")
    return sessionmaker(bind=eng, autoflush=False, expire_on_commit=False), sandbox_id, eng
