import asyncio
import json
from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy import func, select

from app.ai import llm
from app.config import settings
from app.database import SessionLocal
from app.models import (ActionProposal, AutomationReceipt, Document, IntegrationJob, LeaveRequest,
                        Notification, Process, User, now)
from app.services import automation, connectors

from .conftest import login, login_email
from .test_flows import future_week, new_hire_payload


def propose(client, headers, kind, payload):
    result = client.post('/api/assistant/actions?lang=ru', headers=headers, json={'kind': kind, 'payload': payload})
    assert result.status_code == 200, result.text
    return result.json()


def execute(client, headers, p):
    return client.post(f'/api/assistant/actions/{p["id"]}/execute', headers=headers)


def leave_payload(offset=65):
    first, _ = future_week(offset)
    return {'leave_type': 'annual', 'start_date': str(first), 'end_date': str(first)}


def test_chat_prepares_without_executing_and_confirmation_is_idempotent(client):
    emp = login(client, 'employee')
    data = leave_payload()
    before = len(client.get('/api/leave/requests', headers=emp).json())
    answer = client.post('/api/assistant/chat?lang=ru', headers=emp, json={'messages': [
        {'role': 'user', 'content': f'Хочу в отпуск с {data["start_date"]} по {data["end_date"]}'}]}).json()
    p = answer['proposals'][0]
    assert p['status'] == 'pending' and p['analysis']['working_days'] == 1
    assert len(client.get('/api/leave/requests', headers=emp).json()) == before
    assert execute(client, emp, p).status_code == 200
    assert execute(client, emp, p).status_code == 200
    assert len(client.get('/api/leave/requests', headers=emp).json()) == before + 1


def test_action_ownership_expiry_and_cancel(client):
    emp, mgr = login(client, 'employee'), login(client, 'manager')
    p = propose(client, emp, 'leave_request', leave_payload())
    assert execute(client, mgr, p).status_code == 404
    with SessionLocal() as db:
        db.get(ActionProposal, p['id']).expires_at = now() - timedelta(seconds=1)
        db.commit()
    assert execute(client, emp, p).status_code == 409
    p = propose(client, emp, 'leave_request', leave_payload(75))
    assert client.post(f'/api/assistant/actions/{p["id"]}/cancel', headers=emp).status_code == 200
    assert execute(client, emp, p).status_code == 409


def test_actions_enforce_manager_scope_and_employee_permissions(client):
    emp = login(client, 'employee')
    admin = login(client, 'admin')
    body = new_hire_payload(client, admin)
    assert client.post('/api/assistant/actions', headers=emp, json={'kind': 'onboarding', 'payload': body}).status_code == 403
    req = client.post('/api/leave/requests', headers=emp, json=leave_payload()).json()
    assert client.post('/api/assistant/actions', headers=emp, json={'kind': 'leave_decision', 'payload': {'request_id': req['id'], 'decision': 'approve'}}).status_code == 403


def test_hire_preview_confirmation_and_welcome_review_gate(client):
    admin, mgr = login(client, 'admin'), login(client, 'manager')
    p = propose(client, admin, 'onboarding', new_hire_payload(client, admin))
    assert execute(client, admin, p).status_code == 200
    with SessionLocal() as db:
        process = db.scalar(select(Process).where(Process.kind == 'onboarding').order_by(Process.id.desc()))
        pid = process.id
        assert not db.scalar(select(User).where(User.employee_id == process.employee_id)).is_active
    approval = propose(client, mgr, 'confirm_hire', {'process_id': pid})
    assert execute(client, mgr, approval).status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(IntegrationJob).where(IntegrationJob.dedupe_key == f'meeting:{pid}'))
        assert not db.scalar(select(IntegrationJob).where(IntegrationJob.dedupe_key == f'welcome:{pid}'))
        docid = db.scalar(select(Document.id).where(Document.process_id == pid, Document.code == 'welcome_email'))
    doc_approval = propose(client, admin, 'approve_document', {'document_id': docid})
    assert execute(client, admin, doc_approval).status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(IntegrationJob).where(IntegrationJob.dedupe_key == f'welcome:{pid}'))


def test_stale_document_preview_is_rejected_and_transaction_rolls_back(client):
    admin = login(client, 'admin')
    with SessionLocal() as db:
        docid = db.scalar(select(Document.id).where(Document.kind == 'draft'))
    p = propose(client, admin, 'approve_document', {'document_id': docid})
    client.patch(f'/api/documents/{docid}', headers=admin, json={'content': 'Changed after preview'})
    assert execute(client, admin, p).status_code == 409
    with SessionLocal() as db:
        assert db.get(ActionProposal, p['id']).status == 'pending'
        assert db.get(Document, docid).status == 'draft'


def test_manager_policy_is_opt_in_and_only_direct_reports(client):
    emp, top = login(client, 'employee'), login(client, 'manager')
    direct = login_email(client, 'vlad.georgescu@nordvia.demo')
    req = client.post('/api/leave/requests', headers=emp, json=leave_payload()).json()
    assert client.put('/api/automation/policy', headers=emp, json={'enabled': True}).status_code == 403
    assert client.get('/api/automation/policy', headers=direct).json()['enabled'] is False
    client.put('/api/automation/policy', headers=top, json={'enabled': True, 'max_days': 3, 'min_notice_days': 5})
    asyncio.run(automation.run_cycle())
    assert client.get(f'/api/leave/requests/{req["id"]}', headers=emp).json()['status'] == 'pending'
    client.put('/api/automation/policy', headers=direct, json={'enabled': True, 'max_days': 3, 'min_notice_days': 5})
    asyncio.run(automation.run_cycle())
    assert client.get(f'/api/leave/requests/{req["id"]}', headers=emp).json()['status'] == 'approved'


def test_auto_approval_keeps_warnings_and_nonannual_leave_for_manager(client):
    emp = login(client, 'employee')
    direct = login_email(client, 'vlad.georgescu@nordvia.demo')
    client.put('/api/automation/policy', headers=direct, json={'enabled': True, 'max_days': 1, 'min_notice_days': 90})
    annual = client.post('/api/leave/requests', headers=emp, json=leave_payload()).json()
    unpaid = client.post('/api/leave/requests', headers=emp, json={**leave_payload(80), 'leave_type': 'unpaid'}).json()
    asyncio.run(automation.run_cycle())
    for req in (annual, unpaid):
        assert client.get(f'/api/leave/requests/{req["id"]}', headers=emp).json()['status'] == 'pending'


def test_disabled_connectors_are_blocked_and_failure_notifications_do_not_loop(client):
    with SessionLocal() as db:
        j = automation.enqueue(db, 'test-disabled', 'email.notification', {'to': 'test@example.com', 'subject': 'Test', 'body': 'Body'})
        jid = j.id
        db.commit()
    asyncio.run(automation.run_job(jid))
    with SessionLocal() as db:
        assert db.get(IntegrationJob, jid).status == 'blocked'
        count = db.scalar(select(func.count()).select_from(IntegrationJob))
    asyncio.run(automation.run_job(jid))
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(IntegrationJob)) == count


def test_uncertain_mail_requires_reconciliation(client, monkeypatch):
    async def uncertain(*_):
        raise connectors.Uncertain()
    monkeypatch.setattr(connectors, 'dispatch', uncertain)
    with SessionLocal() as db:
        j = automation.enqueue(db, 'uncertain', 'email.notification', {'to': 'test@example.com', 'subject': 'Test', 'body': 'Body'})
        jid = j.id
        db.commit()
    asyncio.run(automation.run_job(jid))
    admin = login(client, 'admin')
    assert client.post(f'/api/automation/jobs/{jid}/retry', headers=admin, json={}).status_code == 409
    assert client.post(f'/api/automation/jobs/{jid}/retry', headers=admin, json={'resolution': 'confirmed_delivered'}).status_code == 200
    with SessionLocal() as db:
        assert db.get(IntegrationJob, jid).status == 'succeeded'


def test_retries_are_bounded_and_success_is_not_repeated(client, monkeypatch):
    calls = []
    async def fail(job, payload):
        calls.append(job.id)
        raise httpx.ConnectError('offline')
    monkeypatch.setattr(connectors, 'dispatch', fail)
    with SessionLocal() as db:
        j = automation.enqueue(db, 'retry', 'calendar.sync', {})
        jid = j.id
        db.commit()
    for _ in range(5):
        with SessionLocal() as db:
            db.get(IntegrationJob, jid).run_after = now() - timedelta(seconds=1)
            db.commit()
        asyncio.run(automation.run_job(jid))
    assert len(calls) == 5
    with SessionLocal() as db:
        assert db.get(IntegrationJob, jid).status == 'failed'
    asyncio.run(automation.run_job(jid))
    assert len(calls) == 5


def test_reminders_are_deduplicated_per_day(client):
    with SessionLocal() as db:
        automation.remind(db)
        db.commit()
        count = db.scalar(select(func.count()).select_from(AutomationReceipt))
        assert count > 0
        automation.remind(db)
        db.commit()
        assert db.scalar(select(func.count()).select_from(AutomationReceipt)) == count


def test_admin_departure_needs_manager_authorization_and_schedules_revoke(client):
    admin, mgr = login(client, 'admin'), login(client, 'manager')
    people = client.get('/api/meta', headers=admin).json()['people']
    employee = next(e for e in people if e['name'] == 'Mihai Popa')
    response = client.post('/api/offboarding', headers=admin, json={'employee_id': employee['id'], 'last_day': str(date.today() + timedelta(days=25)), 'reason': 'resignation'})
    assert response.status_code == 200, response.text
    pid = response.json()['id']
    with SessionLocal() as db:
        assert not db.scalar(select(IntegrationJob).where(IntegrationJob.process_id == pid, IntegrationJob.operation == 'access.revoke'))
    p = propose(client, mgr, 'authorize_departure', {'process_id': pid})
    assert execute(client, mgr, p).status_code == 200
    with SessionLocal() as db:
        job = db.scalar(select(IntegrationJob).where(IntegrationJob.process_id == pid, IntegrationJob.operation == 'access.revoke'))
        assert job.run_after.hour == 18 and job.run_after.date() == date.today() + timedelta(days=25)


def test_calendar_updates_do_not_recreate_existing_event(client, monkeypatch):
    calls = []
    async def dispatch(job, payload):
        calls.append(job.external_id)
        return {'verified': True, 'external_id': 'event-id', 'state': 'calendar_synced'}
    monkeypatch.setattr(connectors, 'dispatch', dispatch)
    emp, mgr = login(client, 'employee'), login(client, 'manager')
    first, last = future_week(65)
    req = client.post('/api/leave/requests', headers=emp, json={'leave_type': 'annual', 'start_date': str(first), 'end_date': str(last)}).json()
    client.post(f'/api/leave/requests/{req["id"]}/decision', headers=mgr, json={'decision': 'approve'})
    with SessionLocal() as db:
        jobid = db.scalar(select(IntegrationJob.id).where(IntegrationJob.leave_id == req['id']))
    asyncio.run(automation.run_job(jobid))
    with SessionLocal() as db:
        r = db.get(LeaveRequest, req['id'])
        r.end_date -= timedelta(days=1)
        automation.on_leave_change(db, r)
        newjob = db.scalar(select(IntegrationJob.id).where(IntegrationJob.leave_id == req['id']).order_by(IntegrationJob.id.desc()))
        db.commit()
    asyncio.run(automation.run_job(newjob))
    assert calls == [None, 'event-id']


def test_signature_waits_for_signed_result_and_checks_hash(client, monkeypatch):
    import hashlib
    monkeypatch.setattr(settings, 'esign_url', 'https://sign.example.com')
    monkeypatch.setattr(settings, 'esign_token', 'test-token')
    responses = iter([{'id': 'request-1'}, {'status': 'pending'}, {'status': 'signed', 'document_sha256': hashlib.sha256(b'contract').hexdigest()}])
    async def handler(request):
        return httpx.Response(200, json=next(responses))
    original_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: original_client(transport=httpx.MockTransport(handler), **kwargs))
    with pytest.raises(connectors.Awaiting) as waiting:
        asyncio.run(connectors.signature({'content': 'contract'}, 'key', None))
    assert waiting.value.external_id == 'request-1'
    signed = asyncio.run(connectors.signature({'content': 'contract'}, 'key', 'request-1'))
    assert signed['verified'] and signed['state'] == 'signed'


def test_gemini_transport_uses_server_key_and_expected_rest_body(monkeypatch):
    seen = []
    async def handler(request):
        seen.append(request)
        return httpx.Response(200, json={'candidates': [{'content': {'role': 'model', 'parts': [{'text': 'Gemini answer'}]}, 'finishReason': 'STOP'}]})
    original_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: original_client(transport=httpx.MockTransport(handler), **kwargs))
    monkeypatch.setenv('GEMINI_API_KEY', 'secret-test-key')
    monkeypatch.setattr(settings, 'ai_mode_setting', 'live')
    result = asyncio.run(llm.complete('System', 'Question', lambda: 'fallback'))
    assert result.mode == 'live' and result.text == 'Gemini answer'
    assert seen[0].headers['x-goog-api-key'] == 'secret-test-key'
    assert 'secret-test-key' not in str(seen[0].url)
    body = json.loads(seen[0].content)
    assert body['systemInstruction']['parts'][0]['text'] == 'System'
    assert body['contents'][0]['parts'][0]['text'] == 'Question'


@pytest.mark.parametrize('status, code', [(403, 'ai.auth'), (429, 'ai.rate_limit'), (500, 'ai.api_error')])
def test_gemini_failures_are_labelled_fallback(monkeypatch, status, code):
    async def handler(request):
        return httpx.Response(status, json={'error': {'message': 'provider error'}})
    original_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: original_client(transport=httpx.MockTransport(handler), **kwargs))
    monkeypatch.setenv('GEMINI_API_KEY', 'test')
    monkeypatch.setattr(settings, 'ai_mode_setting', 'live')
    result = asyncio.run(llm.complete('System', 'Question', lambda: 'fallback'))
    assert result.mode == 'demo' and result.text == 'fallback' and result.error == code


def test_gemini_function_calls_preserve_thought_signature_and_only_prepare(client, monkeypatch):
    from app.ai import assistant
    calls = []
    async def generate(system, contents, tools=None, max_tokens=4000):
        calls.append(json.loads(json.dumps(contents)))
        if len(calls) == 1:
            return {'role': 'model', 'parts': [{'functionCall': {'name': 'prepare_leave_request', 'args': leave_payload()}, 'thoughtSignature': 'opaque-signature'}]}
        return {'role': 'model', 'parts': [{'text': 'Review the action preview.'}]}
    monkeypatch.setattr(assistant, 'generate', generate)
    monkeypatch.setattr(settings, 'ai_mode_setting', 'live')
    emp = login(client, 'employee')
    response = client.post('/api/assistant/chat', headers=emp, json={'messages': [{'role': 'user', 'content': 'Please request leave.'}]})
    assert response.status_code == 200, response.text
    assert response.json()['proposals'][0]['status'] == 'pending'
    assert calls[1][-2]['parts'][0]['thoughtSignature'] == 'opaque-signature'
    assert calls[1][-1]['parts'][0]['functionResponse']['name'] == 'prepare_leave_request'


def test_private_automation_endpoints_are_admin_only(client):
    emp = login(client, 'employee')
    for endpoint in ('/api/automation/status', '/api/automation/jobs'):
        assert client.get(endpoint, headers=emp).status_code == 403
    assert client.post('/api/automation/run', headers=emp).status_code == 403


def test_access_tasks_complete_only_after_verified_integration(client, monkeypatch):
    admin, mgr = login(client, 'admin'), login(client, 'manager')
    process = client.post('/api/onboarding', headers=admin, json=new_hire_payload(client, admin)).json()
    client.post(f'/api/processes/{process["id"]}/approve', headers=mgr)
    with SessionLocal() as db:
        job = db.scalar(select(IntegrationJob).where(IntegrationJob.process_id == process['id'], IntegrationJob.operation == 'access.grant'))
        jid, taskid = job.id, job.task_id
    async def unverified(*args):
        return {'verified': False}
    monkeypatch.setattr(connectors, 'dispatch', unverified)
    asyncio.run(automation.run_job(jid))
    with SessionLocal() as db:
        from app.models import Task
        assert db.get(Task, taskid).status == 'todo'
        db.get(IntegrationJob, jid).run_after = now() - timedelta(seconds=1)
        db.commit()
    async def verified(*args):
        return {'verified': True, 'external_id': 'identity-id', 'state': 'sso_group_granted'}
    monkeypatch.setattr(connectors, 'dispatch', verified)
    asyncio.run(automation.run_job(jid))
    with SessionLocal() as db:
        assert db.get(Task, taskid).status == 'done'
        assert db.get(Task, taskid).executor == 'auto'


def test_local_account_disable_runs_without_external_credentials(client):
    admin, mgr = login(client, 'admin'), login(client, 'manager')
    people = client.get('/api/meta', headers=admin).json()['people']
    employee = next(e for e in people if e['name'] == 'Mihai Popa')
    p = client.post('/api/offboarding', headers=mgr, json={'employee_id': employee['id'], 'last_day': str(date.today()), 'reason': 'resignation'}).json()
    with SessionLocal() as db:
        job = db.scalar(select(IntegrationJob).where(IntegrationJob.process_id == p['id'], IntegrationJob.operation == 'local.account.disable'))
        jid = job.id
        job.run_after = now() - timedelta(seconds=1)
        db.commit()
    asyncio.run(automation.run_job(jid))
    with SessionLocal() as db:
        assert db.scalar(select(User).where(User.employee_id == employee['id'])).is_active is False
        assert db.get(IntegrationJob, jid).status == 'succeeded'


def test_signature_receipt_survives_verification_network_failure(client, monkeypatch):
    monkeypatch.setattr(settings, 'external_enabled', True)
    monkeypatch.setattr(settings, 'esign_url', 'https://sign.example.com')
    monkeypatch.setattr(settings, 'esign_token', 'test-token')
    calls = []
    async def handler(request):
        calls.append(request.method)
        if request.method == 'POST':
            return httpx.Response(200, json={'id': 'saved-receipt'})
        raise httpx.ConnectError('offline')
    original_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: original_client(transport=httpx.MockTransport(handler), **kwargs))
    with SessionLocal() as db:
        job = automation.enqueue(db, 'esign-receipt', 'esign.request', {'content': 'contract'})
        jid = job.id
        db.commit()
    asyncio.run(automation.run_job(jid))
    with SessionLocal() as db:
        job = db.get(IntegrationJob, jid)
        assert job.external_id == 'saved-receipt' and job.status == 'retry'
        job.run_after = now() - timedelta(seconds=1)
        db.commit()
    asyncio.run(automation.run_job(jid))
    assert calls == ['POST', 'GET', 'GET']


def test_graph_calendar_verifies_dates_and_uses_idempotency(client, monkeypatch):
    monkeypatch.setattr(settings, 'graph_mailbox', 'calendar@example.com')
    calls, event = [], {}
    async def graph(method, path, body=None, **kwargs):
        calls.append((method, path))
        if method == 'POST':
            event.update(body, id='event-id')
        return event
    monkeypatch.setattr(connectors, 'graph_request', graph)
    payload = {'subject': 'Absence: Test', 'start': '2027-02-01', 'end_exclusive': '2027-02-03', 'absence': True}
    result = asyncio.run(connectors.calendar(payload, 'dedupe', None))
    assert result['verified'] and event['transactionId']
    assert event['isAllDay'] and event['sensitivity'] == 'private'
    assert calls[-1][0] == 'GET'
    async def wrong_dates(method, path, body=None, **kwargs):
        return {'id': 'event-id', 'subject': payload['subject'], 'start': {'dateTime': 'wrong'}}
    monkeypatch.setattr(connectors, 'graph_request', wrong_dates)
    with pytest.raises(RuntimeError, match='verification_failed'):
        asyncio.run(connectors.calendar(payload, 'dedupe', None))


def test_entra_grants_only_mapped_systems_and_verifies_membership(client, monkeypatch):
    monkeypatch.setattr(settings, 'graph_domain', 'example.com')
    monkeypatch.setattr(settings, 'graph_groups', '{"Slack":"group-id"}')
    calls, member = [], []
    async def graph(method, path, body=None, **kwargs):
        calls.append((method, path))
        if path.startswith('users/'):
            assert '$select=id,accountEnabled' in path
            return {'id': 'user-id', 'accountEnabled': True}
        if method == 'POST':
            member.append(True)
            return {}
        return {'id': 'user-id'} if member else None
    monkeypatch.setattr(connectors, 'graph_request', graph)
    result = asyncio.run(connectors.identity({'email': 'employee@demo.test', 'name': 'Test', 'system': 'Slack'}, True))
    assert result['verified'] and result['state'] == 'sso_group_granted'
    assert len([c for c in calls if c[0] == 'POST']) == 1
    asyncio.run(connectors.identity({'email': 'employee@demo.test', 'name': 'Test', 'system': 'Slack'}, True))
    assert len([c for c in calls if c[0] == 'POST']) == 1
    with pytest.raises(connectors.Blocked, match='system_not_mapped'):
        asyncio.run(connectors.identity({'email': 'employee@demo.test', 'name': 'Test', 'system': 'Unmapped'}, True))


def test_welcome_edit_requires_reapproval_and_does_not_duplicate_delivery(client):
    admin, mgr = login(client, 'admin'), login(client, 'manager')
    p = client.post('/api/onboarding', headers=admin, json=new_hire_payload(client, admin)).json()
    client.post(f'/api/processes/{p["id"]}/approve', headers=mgr)
    doc = next(d for d in p['documents'] if d['code'] == 'welcome_email')
    client.patch(f'/api/documents/{doc["id"]}', headers=admin, json={'status': 'approved'})
    client.patch(f'/api/documents/{doc["id"]}', headers=admin, json={'content': 'Subject: Updated\nNew body'})
    with SessionLocal() as db:
        assert db.get(Document, doc['id']).status == 'draft'
        job = db.scalar(select(IntegrationJob).where(IntegrationJob.dedupe_key == f'welcome:{p["id"]}'))
        with pytest.raises(connectors.Blocked, match='changed_reapproval'):
            automation.guard(db, job)
    client.patch(f'/api/documents/{doc["id"]}', headers=admin, json={'status': 'approved'})
    with SessionLocal() as db:
        job = db.scalar(select(IntegrationJob).where(IntegrationJob.dedupe_key == f'welcome:{p["id"]}'))
        assert json.loads(job.payload_json)['body'] == 'New body'
        assert automation.guard(db, job)
        job.status = 'succeeded'
        db.commit()
    client.patch(f'/api/documents/{doc["id"]}', headers=admin, json={'status': 'approved'})
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(IntegrationJob).where(IntegrationJob.dedupe_key == f'welcome:{p["id"]}')) == 1


def test_native_docusign_creation_poll_and_reconciliation(client, monkeypatch):
    import base64
    import hashlib
    monkeypatch.setattr(settings, 'docusign_account', 'account-id')
    monkeypatch.setattr(settings, 'docusign_token', 'test-oauth')
    payload = {'content': 'Contract <text>', 'signer_email': 'signer@example.com', 'signer_name': 'Test Signer', 'title': 'Contract'}
    digest = hashlib.sha256(payload['content'].encode()).hexdigest()
    requests = []
    completed = []
    async def handler(request):
        requests.append(request)
        if 'transaction_ids' in request.url.params:
            return httpx.Response(200, json={'envelopeTransactionStatuses': []})
        if request.method == 'POST':
            envelope = json.loads(request.content)
            assert envelope['recipients']['signers'][0]['name'] == 'Test Signer'
            assert envelope['transactionId']
            markup = base64.b64decode(envelope['documents'][0]['documentBase64']).decode()
            assert '&lt;text&gt;' in markup and '<text>' not in markup
            return httpx.Response(201, json={'envelopeId': 'envelope-id'})
        if request.url.path.endswith('/custom_fields'):
            return httpx.Response(200, json={'textCustomFields': [{'name': 'relevo_source_sha256', 'value': digest}]})
        return httpx.Response(200, json={'status': 'completed' if completed else 'sent'})
    original_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: original_client(transport=httpx.MockTransport(handler), **kwargs))
    receipts = []
    with pytest.raises(connectors.Awaiting) as waiting:
        asyncio.run(connectors.docusign(payload, 'key', None, receipts.append))
    assert waiting.value.external_id == 'envelope-id' and receipts == ['envelope-id']
    completed.append(True)
    result = asyncio.run(connectors.docusign(payload, 'key', 'envelope-id'))
    assert result['verified'] and result['document_sha256'] == digest
    assert len([r for r in requests if r.method == 'POST']) == 1


def test_signature_action_includes_signer_and_provider_and_deduplicates(client):
    admin = login(client, 'admin')
    with SessionLocal() as db:
        doc = db.scalar(select(Document).where(Document.kind == 'draft'))
        doc.status = 'approved'
        docid, name, email = doc.id, doc.process.employee.full_name, doc.process.employee.personal_email
        db.commit()
    p = propose(client, admin, 'request_signature', {'document_id': docid, 'signer_email': email})
    assert p['details']['signer_name'] == name and p['details']['provider'] == 'docusign'
    assert execute(client, admin, p).status_code == 200
    assert execute(client, admin, p).status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(IntegrationJob).where(IntegrationJob.operation == 'esign.request')) == 1
        job = db.scalar(select(IntegrationJob).where(IntegrationJob.operation == 'esign.request'))
        pid = job.process_id
        job.status, job.external_id = 'succeeded', 'envelope-reference'
        db.commit()
    data = client.get(f'/api/processes/{pid}', headers=admin).json()
    signed = next(d for d in data['documents'] if d['id'] == docid)
    assert signed['signature']['status'] == 'succeeded' and signed['signature']['external_id'] == 'envelope-reference'
    client.patch(f'/api/documents/{docid}', headers=admin, json={'content': 'A different version'})
    data = client.get(f'/api/processes/{pid}', headers=admin).json()
    assert next(d for d in data['documents'] if d['id'] == docid)['signature']['status'] == 'superseded'


def test_alternative_dates_preserve_duration_and_use_same_checks(client):
    from app.services.workdays import count_working_days
    emp = login(client, 'employee')
    result = client.post('/api/leave/alternatives', headers=emp, json={
        'start_date': leave_payload()['start_date'], 'working_days_count': 3})
    assert result.status_code == 200 and result.json()
    for period in result.json():
        assert count_working_days(date.fromisoformat(period['start_date']), date.fromisoformat(period['end_date'])) == 3
        preview = client.post('/api/leave/analyze', headers=emp, json={**period, 'leave_type': 'annual'}).json()
        assert preview['analysis']['recommendation'] == 'approve'


def test_cancelled_hire_cleans_up_verified_external_resources(client, monkeypatch):
    admin, mgr = login(client, 'admin'), login(client, 'manager')
    process = client.post('/api/onboarding', headers=admin, json=new_hire_payload(client, admin)).json()
    client.post(f'/api/processes/{process["id"]}/approve', headers=mgr)
    async def verified(job, payload):
        return {'verified': True, 'external_id': 'external-id', 'state': 'done'}
    monkeypatch.setattr(connectors, 'dispatch', verified)
    with SessionLocal() as db:
        ids = list(db.scalars(select(IntegrationJob.id).where(IntegrationJob.process_id == process['id'],
            IntegrationJob.operation.in_(('calendar.sync', 'access.grant')))))
    for jid in ids:
        asyncio.run(automation.run_job(jid))
    assert client.post(f'/api/processes/{process["id"]}/cancel', headers=admin).status_code == 200
    with SessionLocal() as db:
        cleanups = list(db.scalars(select(IntegrationJob).where(IntegrationJob.process_id == process['id'],
            IntegrationJob.dedupe_key.like('cancel-hire:%'))))
        assert {j.operation for j in cleanups} == {'calendar.sync', 'access.revoke', 'identity.disable'}
        assert all(automation.guard(db, job) for job in cleanups)
