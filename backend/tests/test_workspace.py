import base64
import io
import json
import zipfile
from datetime import date, timedelta

import pymupdf
from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.models import Employee, KnowledgeVersion
from app.services.backups import create_backup, verify_restore
from app.services.document_files import docx_bytes, pdf_bytes
from .conftest import login, login_email


def upload_body(text, name="document.txt"):
    return {"filename": name, "data": base64.b64encode(text.encode()).decode()}


def sandbox(client, role="manager"):
    created = client.post("/api/demo/sessions")
    assert created.status_code == 200, created.text
    capability = {"X-Relevo-Demo": created.json()["demo_token"]}
    auth = client.post("/api/auth/demo-login", headers=capability, json={"role": role})
    assert auth.status_code == 200, auth.text
    return {**capability, "Authorization": f"Bearer {auth.json()['token']}"}


def switch(client, headers, role):
    result = client.post("/api/auth/demo-login", headers=headers, json={"role": role})
    assert result.status_code == 200, result.text
    return {**headers, "Authorization": f"Bearer {result.json()['token']}"}


def create_hire(client, headers, name="Nicoleta"):
    meta = client.get("/api/meta", headers=headers).json()
    dept = next(d for d in meta["departments"] if d["code"] == "ENG")
    manager = next(e for e in meta["people"] if e["name"] == "Alexandra Stan")
    response = client.post("/api/onboarding", headers=headers, json={
        "first_name": name, "last_name": "Testescu", "personal_email": f"{name.lower()}@example.test",
        "position": "Developer", "department_id": dept["id"], "manager_id": manager["id"],
        "start_date": str(date.today() + timedelta(days=20))})
    assert response.status_code == 200, response.text
    return response.json()


def test_demo_sessions_isolate_records_and_reset(client):
    main = login(client, "manager")
    main_hire = create_hire(client, main, "Adrian")
    a, b = sandbox(client), sandbox(client)
    hire = create_hire(client, a)
    names = lambda h: [p["name"] for p in client.get("/api/employees", headers=h).json()]
    assert hire["employee"]["name"] in names(a)
    assert hire["employee"]["name"] not in names(b)
    assert hire["employee"]["name"] not in names(main)
    mixed = {**a, "X-Relevo-Demo": b["X-Relevo-Demo"]}
    assert client.get("/api/employees", headers=mixed).status_code == 401
    admin = switch(client, a, "admin")
    assert client.post("/api/automation/run", headers=admin).status_code == 409
    assert client.post("/api/backups", headers=admin).status_code == 409
    assert client.post("/api/system/reset-demo", headers=admin).status_code == 200
    assert hire["employee"]["name"] not in names(a)
    assert main_hire["employee"]["name"] in names(main)
    assert client.get("/api/employees", headers=b).status_code == 200
    assert client.get("/api/automation/status", headers=login(client, "admin")).status_code == 200


def test_demo_full_journey_uses_real_state(client):
    headers = sandbox(client)
    config = client.get("/api/demo/scenario", headers=headers).json()
    hire = create_hire(client, headers)
    assert hire["status"] == "pending_approval"
    response = client.post(f"/api/processes/{hire['id']}/approve", headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["approved_at"]
    employee = switch(client, headers, "employee")
    leave = client.post("/api/leave/requests", headers=employee, json={"leave_type": "annual",
        "start_date": config["leave_date"], "end_date": config["leave_date"]})
    assert leave.status_code == 200, leave.text
    decision = client.post(f"/api/leave/requests/{leave.json()['id']}/decision", headers=headers, json={"decision": "approve"})
    assert decision.status_code == 200, decision.text
    assert decision.json()["status"] == "approved"
    departure = client.post("/api/offboarding", headers=headers, json={"employee_id": config["departing_id"],
        "last_day": config["last_day"], "reason": "mutual", "handover_to_id": config["receiver_id"]})
    assert departure.status_code == 200, departure.text
    assert departure.json()["status"] == "in_progress"
    assert any(t["executor"] == "human" and t["status"] == "todo" for t in departure.json()["tasks"])
    assert client.get("/api/meta", headers=headers).json()["ai"]["mode"] == "demo"


def test_inbox_scope_and_documents(client):
    manager = login(client, "manager")
    hire = create_hire(client, manager)
    inbox = client.get("/api/inbox", headers=manager).json()["items"]
    assert any(i["key"] == f"process:{hire['id']}" for i in inbox)
    own = client.get("/api/inbox", headers=login(client, "employee")).json()["items"]
    assert not any(i["key"] == f"process:{hire['id']}" for i in own)
    doc = next(d for d in hire["documents"] if d["kind"] == "draft")
    path = f"/api/documents/{doc['id']}"
    initial = client.get(path + "/versions", headers=manager).json()
    assert initial
    edited = "Ședință de predare\nДокумент проверен человеком\nTest <tag> & text"
    assert client.patch(path, headers=manager, json={"content": edited}).status_code == 200
    revisions = client.get(path + "/versions", headers=manager).json()
    assert revisions[0]["content"] == edited
    assert revisions[-1]["content"] != edited
    pdf = client.get(path + "/export/pdf", headers={**manager, "X-Relevo-Lang": "ru"})
    assert pdf.status_code == 200, pdf.text[:200] if not pdf.content.startswith(b"%PDF") else ""
    with pymupdf.open(stream=pdf.content, filetype="pdf") as document:
        text = "".join(p.get_text() for p in document)
        assert "Документ проверен человеком" in text
        assert "Ședință" in text
    preview = client.get(path + "/preview", headers=manager).json()
    assert preview["page"] == 1 and preview["total"] >= 1
    assert base64.b64decode(preview["image"].split(",", 1)[1]).startswith(b"\x89PNG")
    word = client.get(path + "/export/docx", headers=manager)
    with zipfile.ZipFile(io.BytesIO(word.content)) as archive:
        assert "word/styles.xml" in archive.namelist()
        assert "&lt;tag&gt;" in archive.read("word/document.xml").decode()
    uploaded = client.post(path + "/upload", headers=manager, json=upload_body("Replacement draft with source text"))
    assert uploaded.status_code == 200, uploaded.text
    latest = client.get(path + "/versions", headers=manager).json()
    source = next(v for v in latest if v["has_file"])
    assert client.get(f"{path}/versions/{source['id']}/file", headers=manager).content == b"Replacement draft with source text"
    other = login(client, "employee")
    for suffix in ("/versions", "/export/pdf", "/preview", f"/versions/{source['id']}/file"):
        assert client.get(path + suffix, headers=other).status_code == 404
    packet = client.get(f"/api/processes/{hire['id']}/packet", headers=manager)
    with zipfile.ZipFile(io.BytesIO(packet.content)) as archive:
        assert "manifest.json" in archive.namelist()
        assert any(n.endswith(".pdf") for n in archive.namelist())


def test_uploads_reject_invalid_and_preserve_state(client):
    admin = login(client, "admin")
    hire = create_hire(client, admin)
    doc = next(d for d in hire["documents"] if d["kind"] == "required")
    path = f"/api/documents/{doc['id']}/upload"
    assert client.post(path, headers=admin, json={"filename": "evil.pdf", "data": "!!!!"}).status_code == 422
    assert client.post(path, headers=admin, json=upload_body("<script>alert(1)</script>", "file.html")).status_code == 422
    assert client.post(path, headers=admin, json=upload_body("original document")).status_code == 200
    process = client.get(f"/api/processes/{hire['id']}", headers=admin).json()
    assert next(d for d in process["documents"] if d["id"] == doc["id"])["status"] == "received"


def test_knowledge_requires_approval_versions_and_audience(client):
    admin = login(client, "admin")
    employee = login(client, "employee")
    body = {**upload_body("Politica de telemunca: sunt permise doua zile pe saptamana."), "title": "Telemunca", "policy_key": "remote-work"}
    assert client.post("/api/knowledge", headers=employee, json=body).status_code == 403
    first = client.post("/api/knowledge", headers=admin, json=body).json()
    assert client.get("/api/knowledge", headers=employee).json() == []
    query = {"question": "Care este politica de telemunca?"}
    assert client.post("/api/knowledge/ask", headers=employee, json=query).json()["sources"] == []
    assert client.post(f"/api/knowledge/{first['id']}/approve", headers=admin).status_code == 200
    answer = client.post("/api/knowledge/ask", headers=employee, json=query).json()
    assert answer["sources"][0]["version"] == 1
    second = client.post("/api/knowledge", headers=admin, json={**body, **upload_body("Politica de telemunca: trei zile pe saptamana.")}).json()
    assert second["version"] == 2
    assert client.post(f"/api/knowledge/{second['id']}/approve", headers=admin).status_code == 200
    answer = client.post("/api/knowledge/ask", headers=employee, json=query).json()
    assert {s["version"] for s in answer["sources"]} == {2}
    hidden = client.post("/api/knowledge", headers=admin, json={**body, "audience": "staff", "policy_key": "managers-only"}).json()
    client.post(f"/api/knowledge/{hidden['id']}/approve", headers=admin)
    assert hidden["id"] not in [p["id"] for p in client.get("/api/knowledge", headers=employee).json()]
    chat = client.post("/api/assistant/chat", headers=employee, json={"messages": [{"role": "user", "content": query["question"]}]}).json()
    assert chat["sources"] and all(s["policy_id"] != hidden["id"] for s in chat["sources"])


def test_candidate_import_proposals_never_create_employee(client):
    admin = login(client, "admin")
    body = upload_body("First name: Ioana\nLast name: Popescu\nPosition: QA Engineer")
    with SessionLocal() as db:
        before = len(list(db.scalars(select(Employee))))
    result = client.post("/api/onboarding/extract", headers=admin, json=body)
    assert result.status_code == 200, result.text
    assert result.json()["fields"]["first_name"]["value"] == "Ioana"
    assert result.json()["requires_review"] is True
    assert client.post("/api/onboarding/extract", headers=login(client, "employee"), json=body).status_code == 403
    with SessionLocal() as db:
        assert len(list(db.scalars(select(Employee)))) == before


def test_extraction_discards_fabricated_evidence(client, monkeypatch):
    import app.routers.knowledge as route
    admin = login(client, "admin")
    async def fake_generate(*args, **kwargs):
        assert kwargs["response_schema"]["type"] == "object"
        return {"parts": [{"text": json.dumps({"first_name": {"value": "Madeup", "evidence": "not in source"}})}]}
    monkeypatch.setattr(settings, "ai_mode_setting", "live")
    monkeypatch.setattr(route, "generate", fake_generate)
    result = client.post("/api/onboarding/extract", headers=admin, json=upload_body("First name: Ioana"))
    assert result.json()["fields"] == {}


def test_live_candidate_import_and_policy_citations_validate_schema(client, monkeypatch):
    import app.routers.knowledge as route
    admin = login(client, "admin")
    policy = client.post("/api/knowledge", headers=admin, json={**upload_body("Remote work requires approval from the direct manager."),
        "title": "Remote work", "policy_key": "remote"}).json()
    client.post(f"/api/knowledge/{policy['id']}/approve", headers=admin)
    monkeypatch.setattr(settings, "ai_mode_setting", "live")
    async def fake_generate(system, contents, **kwargs):
        assert kwargs["response_schema"]["type"] == "object"
        if "citation_ids" in kwargs["response_schema"]["properties"]:
            data = {"answer": "Fabricated reference", "citation_ids": ["K999:1"]}
        else:
            data = {"first_name": {"value": "Ioana", "evidence": "First name: Ioana"},
                    "last_name": {"value": "Invented", "evidence": "Last name: Popescu"}}
        return {"parts": [{"text": json.dumps(data)}]}
    monkeypatch.setattr(route, "generate", fake_generate)
    candidate = client.post("/api/onboarding/extract", headers=admin, json=upload_body("First name: Ioana\nLast name: Popescu")).json()
    assert candidate["mode"] == "live" and candidate["fields"]["first_name"]["value"] == "Ioana"
    assert "last_name" not in candidate["fields"]
    answer = client.post("/api/knowledge/ask", headers=admin, json={"question": "Remote work?"}).json()
    assert answer["mode"] == "demo" and answer["error"]
    assert "Fabricated reference" not in answer["answer"]
    assert answer["sources"][0]["policy_id"] == policy["id"]


def test_backup_is_restorable_and_includes_uploaded_files(client):
    admin = login(client, "admin")
    hire = create_hire(client, admin)
    doc = hire["documents"][0]
    client.post(f"/api/documents/{doc['id']}/upload", headers=admin, json=upload_body("backup document"))
    result = create_backup()
    assert result["restore_verified"]
    path = settings.data_dir / "backups" / result["filename"]
    assert verify_restore(path)["employees"] > 0
    import sqlite3
    with sqlite3.connect(path) as copy:
        assert copy.execute("SELECT count(*) FROM document_revisions WHERE file_data IS NOT NULL").fetchone()[0] > 0
    assert client.get("/api/backups", headers=login(client, "employee")).status_code == 403
    assert client.get("/api/ready").status_code == 200
