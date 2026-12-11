from datetime import date, timedelta

from app.schemas import valid_cnp
from app.services.workdays import count_working_days, next_working_day, orthodox_easter

from .conftest import login, login_email


def future_week(start_offset: int = 45) -> tuple[date, date]:
    """A Monday-Friday week far enough ahead to avoid seeded leave."""
    d = date.today() + timedelta(days=start_offset)
    while d.weekday() != 0:
        d += timedelta(days=1)
    return d, d + timedelta(days=4)


# ---------------------------------------------------------------- pure rules


def test_orthodox_easter_and_working_days():
    assert orthodox_easter(2026) == date(2026, 4, 12)
    assert orthodox_easter(2027) == date(2027, 5, 2)
    # Christmas week 2026: 25 and 26 Dec are holidays (26 is a Saturday)
    assert count_working_days(date(2026, 12, 21), date(2026, 12, 27)) == 4
    # 1-2 Jan 2027 are holidays (Fri, Sat)
    assert count_working_days(date(2026, 12, 28), date(2027, 1, 3)) == 4


def test_cnp_checksum():
    assert valid_cnp("123") is False
    from app.seed import make_cnp

    assert valid_cnp(make_cnp(date(1990, 5, 17), True, 12, 345))


# ---------------------------------------------------------------- auth and roles


def test_login_and_roles(client):
    assert client.get("/api/dashboard").status_code == 401
    assert client.post("/api/auth/login", json={"email": "admin@nordvia.demo", "password": "wrong"}).status_code == 401
    h = login_email(client, "admin@nordvia.demo")
    assert client.get("/api/auth/me", headers=h).json()["role"] == "admin"
    emp = login(client, "employee")
    assert client.get("/api/audit", headers=emp).status_code == 403
    assert client.get("/api/audit", headers=h).status_code == 200


def test_personal_data_is_masked(client):
    mgr = login(client, "manager")
    people = client.get("/api/employees", headers=mgr).json()
    sorin = next(p for p in people if p["name"] == "Sorin Neagu")
    detail = client.get(f"/api/employees/{sorin['id']}", headers=mgr).json()
    assert set(detail["personal"]["personal_id"]) == {"*"}
    assert detail["personal"]["can_reveal"] is False
    admin = login(client, "admin")
    assert client.post(f"/api/employees/{sorin['id']}/reveal", headers=mgr).status_code == 403
    revealed = client.post(f"/api/employees/{sorin['id']}/reveal", headers=admin).json()
    assert valid_cnp(revealed["personal_id"])
    log = client.get("/api/audit?action=personal_data", headers=admin).json()
    assert log["total"] >= 1


def test_employee_cannot_open_colleague_profile(client):
    emp = login(client, "employee")
    people = client.get("/api/employees", headers=emp).json()
    ana = next(p for p in people if p["name"] == "Ana Dumitrescu")
    assert client.get(f"/api/employees/{ana['id']}", headers=emp).status_code == 403
    assert "leave_available" not in ana


# ---------------------------------------------------------------- leave


def test_leave_request_full_cycle(client):
    emp = login(client, "employee")
    start, end = future_week()
    before = client.get("/api/leave/balance", params={"year": start.year}, headers=emp).json()

    preview = client.post("/api/leave/analyze", json={"leave_type": "annual", "start_date": str(start), "end_date": str(end)},
                          headers=emp).json()
    assert preview["errors"] == []
    assert preview["analysis"]["working_days"] == count_working_days(start, end)

    res = client.post("/api/leave/requests", json={"leave_type": "annual", "start_date": str(start), "end_date": str(end),
                                                   "comment": "Test"}, headers=emp)
    assert res.status_code == 200, res.text
    req = res.json()
    assert req["status"] == "pending"
    assert req["ai_mode"] == "demo" and req["ai_explanation"]
    assert "\u2014" not in req["ai_explanation"] and "\u2013" not in req["ai_explanation"]

    # Overlapping own request is rejected by validation
    dup = client.post("/api/leave/requests", json={"leave_type": "annual", "start_date": str(start), "end_date": str(end)}, headers=emp)
    assert dup.status_code == 422 and dup.json()["detail"] == "leave.overlaps_own"

    # Employee cannot decide; admin cannot decide; manager can
    assert client.post(f"/api/leave/requests/{req['id']}/decision", json={"decision": "approve"}, headers=emp).status_code == 403
    admin = login(client, "admin")
    assert client.post(f"/api/leave/requests/{req['id']}/decision", json={"decision": "approve"}, headers=admin).status_code == 403
    mgr = login(client, "manager")
    queue = client.get("/api/leave/requests", params={"scope": "approvals"}, headers=mgr).json()
    item = next(x for x in queue if x["id"] == req["id"])
    assert item["can_decide"] and item["analysis"]["recommendation"] in ("approve", "review", "reject")

    res = client.post(f"/api/leave/requests/{req['id']}/decision", json={"decision": "approve", "comment": "Ok"}, headers=mgr)
    assert res.status_code == 200, res.text
    after = client.get("/api/leave/balance", params={"year": start.year}, headers=emp).json()
    assert after["used"] == before["used"] + count_working_days(start, end)

    cal = client.get("/api/leave/calendar", params={"start": str(start), "end": str(end)}, headers=emp).json()
    assert any(e["id"] == req["id"] and e["status"] == "approved" for e in cal["entries"])
    again = client.post(f"/api/leave/requests/{req['id']}/decision", json={"decision": "reject", "comment": "Nu acum"}, headers=mgr)
    assert again.status_code == 409


def test_reject_requires_reason_and_conflicts_detected(client):
    mgr = login(client, "manager")
    queue = client.get("/api/leave/requests", params={"scope": "approvals", "status": "pending"}, headers=mgr).json()
    irina = next(x for x in queue if x["employee"]["name"] == "Irina Matei")
    assert irina["analysis"]["overlaps"], "Irina overlaps with Ana in the seed"
    assert irina["analysis"]["recommendation"] == "review"
    robert = next(x for x in queue if x["employee"]["name"] == "Robert Sandu")
    assert robert["analysis"]["coverage"]["shortage_days"]
    res = client.post(f"/api/leave/requests/{irina['id']}/decision", json={"decision": "reject"}, headers=mgr)
    assert res.status_code == 422
    res = client.post(f"/api/leave/requests/{irina['id']}/decision", json={"decision": "reject", "comment": "Echipa e descoperită"}, headers=mgr)
    assert res.status_code == 200 and res.json()["status"] == "rejected"


def test_manager_scope_is_limited(client):
    vlad = login_email(client, "vlad.georgescu@nordvia.demo")
    queue = client.get("/api/leave/requests", params={"scope": "approvals"}, headers=vlad).json()
    assert all(x["employee"]["department"]["code"] == "ENG" for x in queue)
    mgr = login(client, "manager")
    robert = next(x for x in client.get("/api/leave/requests", params={"scope": "approvals", "status": "pending"}, headers=mgr).json()
                  if x["employee"]["name"] == "Robert Sandu")
    res = client.post(f"/api/leave/requests/{robert['id']}/decision", json={"decision": "approve"}, headers=vlad)
    assert res.status_code == 403


def test_leave_validation(client):
    emp = login(client, "employee")
    past = date.today() - timedelta(days=10)
    res = client.post("/api/leave/requests", json={"leave_type": "annual", "start_date": str(past), "end_date": str(past)}, headers=emp)
    assert res.status_code == 422
    start, end = future_week(60)
    res = client.post("/api/leave/requests", json={"leave_type": "annual", "start_date": str(end), "end_date": str(start)}, headers=emp)
    assert res.status_code == 422 and res.json()["detail"] == "leave.end_before_start"
    sat = start + timedelta(days=5)
    res = client.post("/api/leave/requests", json={"leave_type": "annual", "start_date": str(sat), "end_date": str(sat + timedelta(days=1))}, headers=emp)
    assert res.json()["detail"] == "leave.no_working_days"


# ---------------------------------------------------------------- onboarding


def new_hire_payload(client, headers, **over):
    meta = client.get("/api/meta", headers=headers).json()
    eng = next(d for d in meta["departments"] if d["code"] == "ENG")
    vlad = next(p for p in meta["people"] if p["name"] == "Vlad Georgescu")
    ana = next(p for p in meta["people"] if p["name"] == "Ana Dumitrescu")
    body = {"first_name": "Ioana", "last_name": "Petrescu", "personal_email": "ioana.petrescu@example.com",
            "phone": "+40 744 123 456", "position": "UX Designer", "department_id": eng["id"], "manager_id": vlad["id"],
            "buddy_id": ana["id"], "start_date": str(next_working_day(date.today() + timedelta(days=14))),
            "work_mode": "hybrid", "contract_type": "permanent", "annual_leave_days": 21}
    body.update(over)
    return body


def test_onboarding_full_cycle(client):
    admin = login(client, "admin")
    bad = client.post("/api/onboarding", json=new_hire_payload(client, admin, personal_email="nope", personal_id="1234567890123"), headers=admin)
    assert bad.status_code == 422
    fields = {e["field"] for e in bad.json()["errors"]}
    assert {"personal_email", "personal_id"} <= fields

    res = client.post("/api/onboarding", json=new_hire_payload(client, admin), headers=admin)
    assert res.status_code == 200, res.text
    p = res.json()
    assert p["status"] == "pending_approval"
    assert p["ai_plan"] and p["welcome_email"]
    assert {t["executor"] for t in p["tasks"]} == {"auto", "ai", "human"}
    assert any(d["kind"] == "required" for d in p["documents"])
    human = [t for t in p["tasks"] if t["executor"] == "human"]

    # Tasks are locked until the manager confirms the hire
    locked = client.patch(f"/api/tasks/{human[0]['id']}", json={"done": True}, headers=admin)
    assert locked.status_code == 409 and locked.json()["detail"] == "process.not_approved"
    assert client.post(f"/api/processes/{p['id']}/approve", headers=admin).status_code == 403

    mgr = login(client, "manager")
    res = client.post(f"/api/processes/{p['id']}/approve", headers=mgr)
    assert res.status_code == 200 and res.json()["status"] == "in_progress"

    # Completing an equipment task really assigns the equipment
    eq_task = next(t for t in human if t["link_type"] == "equipment")
    res = client.patch(f"/api/tasks/{eq_task['id']}", json={"done": True}, headers=admin).json()
    emp_detail = client.get(f"/api/employees/{p['employee']['id']}", headers=admin).json()
    assert any(e["status"] == "assigned" for e in emp_detail["equipment"])

    for phase in ("before_start", "day_one", "first_week", "first_month"):
        r = client.post(f"/api/processes/{p['id']}/phases/{phase}/complete", headers=admin)
        assert r.status_code in (200, 409)
    final = client.get(f"/api/processes/{p['id']}", headers=admin).json()
    assert final["status"] == "completed"
    assert client.get(f"/api/employees/{p['employee']['id']}", headers=admin).json()["status"] == "active"


def test_manager_cannot_hire_outside_scope(client):
    vlad = login_email(client, "vlad.georgescu@nordvia.demo")
    meta = client.get("/api/meta", headers=vlad).json()
    larisa = next(p for p in meta["people"] if p["name"] == "Larisa Constantin")
    res = client.post("/api/onboarding", json=new_hire_payload(client, vlad, manager_id=larisa["id"]), headers=vlad)
    assert res.status_code == 403


# ---------------------------------------------------------------- offboarding


def test_offboarding_full_cycle(client):
    admin = login(client, "admin")
    meta = client.get("/api/meta", headers=admin).json()
    daniel = next(p for p in meta["people"] if p["name"] == "Daniel Radu")
    larisa = next(p for p in meta["people"] if p["name"] == "Larisa Constantin")
    last = next_working_day(date.today() + timedelta(days=20))
    res = client.post("/api/offboarding", json={"employee_id": daniel["id"], "last_day": str(last), "reason": "resignation",
                                                "handover_to_id": larisa["id"]}, headers=admin)
    assert res.status_code == 200, res.text
    p = res.json()
    assert p["exit_questions"] and p["ai_plan"]
    phases = {t["phase"] for t in p["tasks"]}
    assert {"documents", "handover", "equipment", "access", "final"} <= phases
    # Daniel's pending January leave starts after his last day? Only if so it is cancelled.
    dup = client.post("/api/offboarding", json={"employee_id": daniel["id"], "last_day": str(last), "reason": "resignation"}, headers=admin)
    assert dup.status_code == 409

    mgr = login(client, "manager")
    early = client.post(f"/api/processes/{p['id']}/confirm", headers=mgr)
    assert early.status_code == 409 and early.json()["detail"] == "offboarding.tasks_open"

    for phase in ("documents", "handover", "equipment", "access", "final"):
        client.post(f"/api/processes/{p['id']}/phases/{phase}/complete", headers=mgr)
    state = client.get(f"/api/processes/{p['id']}", headers=mgr).json()
    assert state["status"] == "awaiting_confirmation", [t["title_en"] for t in state["tasks"] if t["status"] != "done"]
    done = client.post(f"/api/processes/{p['id']}/confirm", headers=mgr)
    assert done.status_code == 200 and done.json()["status"] == "completed"
    emp = client.get(f"/api/employees/{daniel['id']}", headers=admin).json()
    assert emp["status"] == "archived"
    assert all(a["status"] == "revoked" for a in emp["access"])
    assert all(e["status"] == "returned" for e in emp["equipment"])
    # The archived person can no longer log in
    assert client.post("/api/auth/login", json={"email": "daniel.radu@nordvia.demo", "password": "demo1234"}).status_code == 403


def test_offboarding_cancels_future_leave(client):
    admin = login(client, "admin")
    mgr = login(client, "manager")
    queue = client.get("/api/leave/requests", params={"scope": "approvals", "status": "cancelled"}, headers=mgr).json()
    assert any(x["employee"]["name"] == "Sorin Neagu" for x in queue)
    sorin = client.get("/api/processes", params={"kind": "offboarding"}, headers=admin).json()
    assert any(p["employee"]["name"] == "Sorin Neagu" and p["status"] == "in_progress" for p in sorin)


# ---------------------------------------------------------------- assistant and dashboard


def test_dashboard_and_assistant(client):
    mgr = login(client, "manager")
    d = client.get("/api/dashboard", headers=mgr).json()
    assert d["kpis"]["active_employees"] >= 15
    assert d["insights"]
    brief = client.post("/api/dashboard/brief", headers=mgr).json()
    assert brief["mode"] == "demo" and brief["text"]

    emp = login(client, "employee")
    assert client.get("/api/dashboard", headers=emp).json()["view"] == "employee"
    ans = client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "Câte zile de concediu mai am?"}]},
                      headers=emp).json()
    assert ans["mode"] == "demo" and "get_leave_balance" in ans["tools_used"]
    assert "Mihai Popa" in ans["answer"]
    # Employee asking about a colleague's balance is refused by the tool layer
    ans = client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "Câte zile de concediu are Ana Dumitrescu?"}]},
                      headers=emp).json()
    assert "acces" in ans["answer"].lower()
    ans = client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "Există conflicte în calendar luna asta?"}]},
                      headers=mgr).json()
    assert "check_schedule_conflicts" in ans["tools_used"]
    ans = client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "Care este politica de telemuncă?"}]},
                      headers=emp).json()
    assert "hibrid" in ans["answer"].lower()


def test_reset_demo_admin_only(client):
    emp = login(client, "employee")
    assert client.post("/api/system/reset-demo", headers=emp).status_code == 403
    admin = login(client, "admin")
    assert client.post("/api/system/reset-demo", headers=admin).status_code == 200


def test_live_mode_without_credentials_falls_back_to_labelled_demo(monkeypatch):
    """If the model cannot be reached, the app keeps working and marks the text as simulated."""
    import asyncio

    from app.ai.llm import complete
    from app.config import settings

    monkeypatch.setattr(settings, "ai_mode_setting", "live")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    monkeypatch.setenv("ANTHROPIC_PROFILE", "relevo-test-missing-profile")
    result = asyncio.run(complete("system", "prompt", lambda: "template text", 100))
    assert result.mode == "demo"
    assert result.error
    assert result.text == "template text"


def test_russian_interface_language(client):
    """lang=ru gives Russian generated texts and every stored text has a Russian version."""
    admin = login(client, "admin")
    p = client.post("/api/onboarding?lang=ru", json=new_hire_payload(client, admin, last_name="Rusu"), headers=admin).json()
    assert p["ai_plan"].startswith("## План адаптации")
    assert p["welcome_email"].startswith("Тема:")
    assert all(t["title_ru"] for t in p["tasks"])
    assert all(d["title_ru"] for d in p["documents"])
    meta = client.get("/api/meta", headers=admin).json()
    assert all(d["name_ru"] for d in meta["departments"])

    mgr = login(client, "manager")
    notes = client.get("/api/notifications", headers=mgr).json()
    items = notes["items"] if isinstance(notes, dict) else notes
    assert any(n["title_ru"].startswith("Подтвердите найм") for n in items)

    emp = login(client, "employee")
    start, end = future_week(60)
    res = client.post("/api/leave/requests?lang=ru", json={"leave_type": "annual", "start_date": str(start),
                                                           "end_date": str(end)}, headers=emp).json()
    assert res["ai_explanation"].startswith("Рекомендация:")

    ans = client.post("/api/assistant/chat?lang=ru", json={"messages": [{"role": "user", "content": "Сколько дней отпуска у меня осталось?"}]},
                      headers=emp).json()
    assert "get_leave_balance" in ans["tools_used"] and "доступно" in ans["answer"]
    ans = client.post("/api/assistant/chat?lang=ru", json={"messages": [{"role": "user", "content": "Какая политика удалённой работы?"}]},
                      headers=emp).json()
    assert "search_policies" in ans["tools_used"] and "гибрид" in ans["answer"].lower()
    ans = client.post("/api/assistant/chat?lang=ru", json={"messages": [{"role": "user", "content": "Кто в отпуске 24 декабря?"}]},
                      headers=mgr).json()
    assert "who_is_absent" in ans["tools_used"]
    brief = client.post("/api/dashboard/brief?lang=ru", headers=mgr).json()
    assert brief["text"]
    # Demo explanations saved in Romanian are rebuilt in the viewer's language
    rows = client.get("/api/leave/requests?scope=approvals&status=pending&lang=ru", headers=mgr).json()
    assert rows and all(r["ai_explanation"].startswith("Рекомендация:") for r in rows if r["ai_mode"] == "demo")
    rows = client.get("/api/leave/requests?scope=approvals&status=pending", headers=mgr).json()
    assert all(r["ai_explanation"].startswith("Recomandare:") for r in rows if r["ai_mode"] == "demo")


def test_demo_process_texts_follow_the_interface_language(client):
    admin = login(client, "admin")
    procs = client.get("/api/processes?kind=offboarding", headers=admin).json()
    pid = procs[0]["id"]
    ro = client.get(f"/api/processes/{pid}", headers=admin).json()
    ru = client.get(f"/api/processes/{pid}", headers={**admin, "X-Relevo-Lang": "ru"}).json()
    en = client.get(f"/api/processes/{pid}?lang=en", headers=admin).json()
    assert ro["ai_plan"].startswith("## Plan de predare")
    assert ru["ai_plan"].startswith("## План передачи дел")
    assert en["ai_plan"].startswith("## Handover plan")
    assert ru["exit_questions"] and all(any("а" <= c <= "я" for c in q.lower()) for q in ru["exit_questions"])

    onb = client.get("/api/processes?kind=onboarding", headers=admin).json()[0]
    p = client.get(f"/api/processes/{onb['id']}", headers={**admin, "X-Relevo-Lang": "ru"}).json()
    assert p["ai_plan"].startswith("## План адаптации") and p["welcome_email"].startswith("Тема:")
    # Once a person edits the welcome draft, the edited text is shown as written in every language
    doc = next(d for d in p["documents"] if d["code"] == "welcome_email")
    client.patch(f"/api/documents/{doc['id']}", json={"content": "Subiect: Bine ai venit\n\nText editat de HR."}, headers=admin)
    p = client.get(f"/api/processes/{onb['id']}", headers={**admin, "X-Relevo-Lang": "ru"}).json()
    assert p["welcome_email"].startswith("Subiect: Bine ai venit")
