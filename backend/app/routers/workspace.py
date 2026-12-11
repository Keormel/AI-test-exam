import io
import json
import zipfile
import base64
from datetime import date
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
import pymupdf
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..activity import log_action
from ..database import get_db
from ..i18n import ViewLang
from ..models import Document, DocumentRevision, KnowledgeVersion, LeaveRequest, Process, Task, now
from ..security import CurrentUser, can_view_employee, get_current_user, manages, require_roles
from ..services.document_files import decode_file, docx_bytes, pdf_bytes
from ..services.processes import can_complete_task

router = APIRouter(prefix="/api", tags=["workspace"])


@router.get("/backups")
def backups(db: Session = Depends(get_db), current: CurrentUser = Depends(require_roles("admin"))):
    if db.info.get("sandbox_id"):
        return {"isolated_demo": True, "items": []}
    from ..services.backups import list_backups
    return {"isolated_demo": False, "items": list_backups()}


@router.post("/backups")
def make_backup(db: Session = Depends(get_db), current: CurrentUser = Depends(require_roles("admin"))):
    if db.info.get("sandbox_id"):
        raise HTTPException(409, "demo.external_disabled")
    from ..services.backups import create_backup
    result = create_backup()
    log_action(db, current, "backup.verified", None, None, filename=result["filename"])
    db.commit()
    return result


class UploadIn(BaseModel):
    filename: str = Field(min_length=1, max_length=200)
    data: str = Field(min_length=1, max_length=7_000_000)


def load_document(db, current, document_id):
    doc = db.get(Document, document_id)
    if not doc or not can_view_employee(db, current, doc.process.employee):
        raise HTTPException(404, "document.not_found")
    return doc


def download(data, media, filename, inline=False):
    return Response(content=data, media_type=media, headers={
        "Content-Disposition": f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{quote(filename)}",
        "X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store",
        "Content-Security-Policy": "sandbox"})


@router.get("/inbox")
def inbox(lang: ViewLang, db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    items = []
    def add(key, kind, title, person, href, due=None, detail=None):
        items.append({"key": key, "kind": kind, "title": title, "person": person, "href": href,
                      "due": due.isoformat() if due else None, "overdue": bool(due and due < date.today()), "detail": detail})
    if current.role == "manager":
        for req in db.scalars(select(LeaveRequest).where(LeaveRequest.status == "pending")):
            if manages(db, current, req.employee):
                add(f"leave:{req.id}", "leave", "inbox.leave", req.employee.full_name, "/leave?tab=approvals", req.start_date,
                    f"{req.start_date} - {req.end_date} · {req.working_days}")
    for process in db.scalars(select(Process).where(Process.status.notin_(("completed", "cancelled")))):
        manager = manages(db, current, process.employee)
        visible = can_view_employee(db, current, process.employee)
        href = f"/{process.kind}/{process.id}"
        if manager and (process.status in ("pending_approval", "awaiting_confirmation") or
                        (process.kind == "offboarding" and not process.approved_at)):
            add(f"process:{process.id}", "decision", f"inbox.{process.kind}", process.employee.full_name, href, process.key_date)
        if process.status != "pending_approval":
            for task in process.tasks:
                if task.status == "todo" and can_complete_task(db, current, task):
                    add(f"task:{task.id}", "task", getattr(task, f"title_{lang}") or task.title_ro,
                        process.employee.full_name, href, task.due_date, task.assignee.full_name if task.assignee else task.assignee_type)
        if visible and (current.role == "admin" or manager):
            for doc in process.documents:
                if doc.kind == "draft" and doc.status == "draft":
                    add(f"document:{doc.id}", "document", getattr(doc, f"title_{lang}") or doc.title_ro,
                        process.employee.full_name, href + "?tab=documents", process.key_date)
    if current.role == "admin":
        for policy in db.scalars(select(KnowledgeVersion).where(KnowledgeVersion.status == "draft")):
            add(f"policy:{policy.id}", "policy", policy.title, f"v{policy.version}", "/knowledge")
    items.sort(key=lambda i: (not i["overdue"], i["due"] or "9999", i["key"]))
    return {"items": items, "total": len(items), "overdue": sum(i["overdue"] for i in items)}


@router.get("/documents/{document_id}/versions")
def versions(document_id: int, db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    load_document(db, current, document_id)
    return [{"id": r.id, "status": r.status, "actor": r.actor, "created_at": r.created_at.isoformat(),
             "content": r.content, "filename": r.file_name, "media_type": r.media_type, "has_file": r.file_data is not None}
            for r in db.scalars(select(DocumentRevision).where(DocumentRevision.document_id == document_id)
                                .order_by(DocumentRevision.id.desc()))]


@router.post("/documents/{document_id}/upload")
def upload_document(document_id: int, body: UploadIn, db: Session = Depends(get_db),
                    current: CurrentUser = Depends(require_roles("admin", "manager"))):
    doc = load_document(db, current, document_id)
    if doc.process.status in ("completed", "cancelled"):
        raise HTTPException(409, "process.closed")
    name, data, text, media = decode_file(body.filename, body.data)
    # Preserve the previous document even when imported from a database predating revision history.
    if not db.scalar(select(DocumentRevision.id).where(DocumentRevision.document_id == doc.id).limit(1)):
        db.add(DocumentRevision(document_id=doc.id, content=doc.content, status=doc.status, actor="Relevo"))
    doc.status = "received" if doc.kind == "required" else "draft"
    if doc.kind == "draft":
        if not text or len(text) > 20000:
            raise HTTPException(422, "file.no_text")
        doc.content = text
    doc.updated_at = now()
    db.add(DocumentRevision(document_id=doc.id, content=text, status=doc.status, actor=current.name,
                            file_name=name, media_type=media, file_data=data))
    from ..services.automation import on_document_change
    on_document_change(db, doc)
    log_action(db, current, "document.uploaded", "document", doc.id, filename=name, bytes=len(data))
    db.commit()
    return {"ok": True}


@router.get("/documents/{document_id}/versions/{revision_id}/file")
def original(document_id: int, revision_id: int, db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    load_document(db, current, document_id)
    revision = db.get(DocumentRevision, revision_id)
    if not revision or revision.document_id != document_id or revision.file_data is None:
        raise HTTPException(404, "document.not_found")
    return download(revision.file_data, revision.media_type, revision.file_name)


@router.get("/documents/{document_id}/export/{fmt}")
def export_document(document_id: int, fmt: Literal["pdf", "docx"], lang: ViewLang,
                    db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    doc = load_document(db, current, document_id)
    title = getattr(doc, f"title_{lang}") or doc.title_ro
    label = {"ro": "Stare", "en": "Status", "ru": "Статус"}[lang]
    content = f"{label}: {doc.status}\n\n{doc.content or ''}"
    data = pdf_bytes(title, content) if fmt == "pdf" else docx_bytes(title, content)
    media = "application/pdf" if fmt == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return download(data, media, f"relevo-{doc.id}.{fmt}")


@router.get("/documents/{document_id}/preview")
def preview_document(document_id: int, lang: ViewLang, page: int = 1,
                     db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    doc = load_document(db, current, document_id)
    title = getattr(doc, f"title_{lang}") or doc.title_ro
    label = {"ro": "Stare", "en": "Status", "ru": "Статус"}[lang]
    data = pdf_bytes(title, f"{label}: {doc.status}\n\n{doc.content or ''}")
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        if not 1 <= page <= len(pdf):
            raise HTTPException(422, "file.invalid")
        png = pdf[page - 1].get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5)).tobytes("png")
        return {"page": page, "total": len(pdf), "image": "data:image/png;base64," + base64.b64encode(png).decode()}


@router.get("/processes/{process_id}/packet")
def packet(process_id: int, lang: ViewLang, db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    process = db.get(Process, process_id)
    if not process or not can_view_employee(db, current, process.employee):
        raise HTTPException(404, "process.not_found")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for doc in process.documents:
            if doc.content:
                title = getattr(doc, f"title_{lang}") or doc.title_ro
                archive.writestr(f"{doc.id}-{doc.code}.pdf", pdf_bytes(title, f"Status: {doc.status}\n\n{doc.content}"))
        archive.writestr("manifest.json", json.dumps({"employee": process.employee.full_name, "process": process.kind,
            "status": process.status, "documents": [{"id": d.id, "code": d.code, "status": d.status} for d in process.documents]}, ensure_ascii=False, indent=2))
    return download(out.getvalue(), "application/zip", f"relevo-process-{process_id}.zip")
