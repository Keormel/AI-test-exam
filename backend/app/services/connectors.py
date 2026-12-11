"""External adapters. No simulated successes; credentials are only read on the server."""
import asyncio
import base64
import hashlib
import html
import json
import secrets
import smtplib
import ssl
import uuid
from datetime import timedelta
from email.message import EmailMessage
from urllib.parse import quote, urlparse

import httpx

from ..config import settings


class Blocked(Exception):
    pass


class Awaiting(Exception):
    def __init__(self, external_id):
        self.external_id = external_id


class Uncertain(Exception):
    """Sending may have succeeded. Require reconciliation instead of duplicating mail."""


def connector_status():
    return {"external_enabled": settings.external_enabled,
            "smtp": bool(settings.smtp_host and settings.smtp_from),
            "graph": bool(settings.graph_tenant and settings.graph_client and settings.graph_secret),
            "calendar": bool(settings.graph_mailbox),
            "identity": bool(settings.graph_domain),
            "esign": bool(settings.docusign_account and settings.docusign_token) if settings.esign_provider == "docusign"
                else bool(settings.esign_url and settings.esign_token)}


def send_mail(payload, key):
    if not settings.smtp_host or not settings.smtp_from:
        raise Blocked("connector.smtp_not_configured")
    if any("\n" in str(payload.get(k, "")) or "\r" in str(payload.get(k, "")) for k in ("to", "subject")):
        raise Blocked("connector.invalid_mail_header")
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = settings.smtp_from, payload["to"], payload["subject"]
    message["Message-ID"] = f"<{hashlib.sha256(key.encode()).hexdigest()}@relevo>"
    message.set_content(payload["body"])
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        if settings.smtp_tls:
            smtp.starttls(context=ssl.create_default_context())
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password)
        try:
            refused = smtp.send_message(message)
            if refused:
                raise Blocked("connector.mail_refused")
        except (smtplib.SMTPServerDisconnected, TimeoutError, OSError) as exc:
            raise Uncertain("connector.mail_delivery_uncertain") from exc
    return {"verified": True, "external_id": str(message["Message-ID"]), "state": "accepted_by_smtp"}


async def graph_request(method, path, body=None, *, missing_ok=False):
    if not all((settings.graph_tenant, settings.graph_client, settings.graph_secret)):
        raise Blocked("connector.graph_not_configured")
    async with httpx.AsyncClient(timeout=25, follow_redirects=False) as client:
        auth = await client.post(f"https://login.microsoftonline.com/{quote(settings.graph_tenant, safe='')}/oauth2/v2.0/token",
            data={"client_id": settings.graph_client, "client_secret": settings.graph_secret,
                  "grant_type": "client_credentials", "scope": "https://graph.microsoft.com/.default"})
        auth.raise_for_status()
        response = await client.request(method, "https://graph.microsoft.com/v1.0/" + path.lstrip("/"),
            headers={"Authorization": "Bearer " + auth.json()["access_token"],
                     "Prefer": 'outlook.timezone="E. Europe Standard Time"'}, json=body)
        if missing_ok and response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json() if response.content else {}


def graph_upn(payload):
    if not settings.graph_domain or not all(c.isalnum() or c in ".-" for c in settings.graph_domain):
        raise Blocked("connector.graph_domain_not_configured")
    return payload["email"].split("@")[0] + "@" + settings.graph_domain


async def identity(payload, grant):
    # Only explicitly mapped systems are managed through Entra SSO groups.
    try:
        groups = json.loads(settings.graph_groups)
    except ValueError:
        raise Blocked("connector.invalid_group_mapping")
    group_id = groups.get(payload["system"])
    if not group_id:
        raise Blocked("connector.system_not_mapped")
    upn = graph_upn(payload)
    user_path = "users/" + quote(upn, safe="")
    user = await graph_request("GET", user_path + "?$select=id,accountEnabled", missing_ok=True)
    if grant and user is None:
        await graph_request("POST", "users", {"accountEnabled": True, "displayName": payload["name"],
            "mailNickname": upn.split("@")[0], "userPrincipalName": upn,
            "passwordProfile": {"forceChangePasswordNextSignIn": True, "password": secrets.token_urlsafe(32) + "A1!"}})
        user = await graph_request("GET", user_path + "?$select=id,accountEnabled")
    if user is None:
        return {"verified": True, "external_id": upn, "state": "user_absent"}
    if grant and user.get("accountEnabled") is not True:
        raise Blocked("connector.identity_disabled")
    group_path = f"groups/{quote(str(group_id), safe='')}/members"
    membership = await graph_request("GET", group_path + "/" + quote(user["id"], safe=""), missing_ok=True)
    if grant and not membership:
        await graph_request("POST", group_path + "/$ref", {"@odata.id": f"https://graph.microsoft.com/v1.0/directoryObjects/{user['id']}"})
    elif not grant and membership:
        await graph_request("DELETE", group_path + "/" + quote(user["id"], safe="") + "/$ref")
    membership = await graph_request("GET", group_path + "/" + quote(user["id"], safe=""), missing_ok=True)
    if bool(membership) != grant:
        raise RuntimeError("connector.verification_failed")
    return {"verified": True, "external_id": user["id"], "state": "sso_group_granted" if grant else "sso_group_revoked"}


async def calendar(payload, key, previous_id, save_receipt=None):
    if not settings.graph_mailbox:
        raise Blocked("connector.calendar_not_configured")
    base = "users/" + quote(settings.graph_mailbox, safe="") + "/events"
    if payload.get("cancelled"):
        if previous_id:
            event = await graph_request("GET", base + "/" + quote(previous_id, safe=""), missing_ok=True)
            if event:
                await graph_request("DELETE", base + "/" + quote(previous_id, safe=""))
            if await graph_request("GET", base + "/" + quote(previous_id, safe=""), missing_ok=True):
                raise RuntimeError("connector.verification_failed")
        return {"verified": True, "external_id": previous_id, "state": "cancelled"}
    event_body = {"subject": payload["subject"], "isAllDay": not bool(payload.get("start_time")),
        "showAs": "oof" if payload.get("absence") else "busy",
        "sensitivity": "private", "start": {"dateTime": payload["start"] + "T" + payload.get("start_time", "00:00:00"), "timeZone": "E. Europe Standard Time"},
        "end": {"dateTime": payload["end_exclusive"] + "T" + payload.get("end_time", "00:00:00"), "timeZone": "E. Europe Standard Time"}}
    if payload.get("attendees"):
        event_body["attendees"] = [{"emailAddress": {"address": address}, "type": "required"} for address in payload["attendees"]]
    if previous_id:
        result = await graph_request("PATCH", base + "/" + quote(previous_id, safe=""), event_body)
    else:
        event_body["transactionId"] = str(uuid.uuid5(uuid.NAMESPACE_URL, key))
        result = await graph_request("POST", base, event_body)
    if save_receipt:
        save_receipt(result["id"])
    verified = await graph_request("GET", base + "/" + quote(result["id"], safe=""))
    if (verified.get("subject") != payload["subject"] or
            not verified.get("start", {}).get("dateTime", "").startswith(event_body["start"]["dateTime"]) or
            not verified.get("end", {}).get("dateTime", "").startswith(event_body["end"]["dateTime"])):
        raise RuntimeError("connector.verification_failed")
    return {"verified": True, "external_id": result["id"], "state": "calendar_synced"}


async def signature(payload, key, external_id, save_receipt=None):
    # A small documented contract allows an organisation's signing provider to be connected.
    if not settings.esign_token or urlparse(settings.esign_url).scheme != "https":
        raise Blocked("connector.esign_not_configured")
    base = settings.esign_url.rstrip("/") + "/requests"
    async with httpx.AsyncClient(timeout=25, follow_redirects=False) as client:
        headers = {"Authorization": "Bearer " + settings.esign_token, "Idempotency-Key": key}
        if not external_id:
            response = await client.post(base, headers=headers, json=payload)
            response.raise_for_status()
            external_id = str(response.json()["id"])
            if save_receipt:
                save_receipt(external_id)
        response = await client.get(base + "/" + quote(external_id, safe=""), headers=headers)
        response.raise_for_status()
        result = response.json()
    if result.get("status") in ("declined", "expired", "cancelled"):
        raise Blocked("connector.signature_" + result["status"])
    if result.get("status") != "signed":
        raise Awaiting(external_id)
    if not result.get("document_sha256") or result["document_sha256"] != hashlib.sha256(payload["content"].encode()).hexdigest():
        raise Blocked("connector.signature_hash_mismatch")
    return {"verified": True, "external_id": external_id, "state": "signed", "document_sha256": result["document_sha256"]}


async def docusign(payload, key, external_id, save_receipt=None, created_at=None):
    """Native remote-signing flow. Provider completion plus source-hash correlation."""
    parsed = urlparse(settings.docusign_base)
    if (not settings.docusign_account or not settings.docusign_token or parsed.scheme != "https" or
            not parsed.hostname or not parsed.hostname.endswith(".docusign.net")):
        raise Blocked("connector.esign_not_configured")
    if not payload.get("signer_name"):
        raise Blocked("connector.signer_name_required")
    base = settings.docusign_base.rstrip("/") + "/v2.1/accounts/" + quote(settings.docusign_account, safe="") + "/envelopes"
    transaction = str(uuid.uuid5(uuid.NAMESPACE_URL, key))
    digest = hashlib.sha256(payload["content"].encode()).hexdigest()
    async with httpx.AsyncClient(timeout=25, follow_redirects=False) as client:
        headers = {"Authorization": "Bearer " + settings.docusign_token}
        if not external_id:
            # Reconcile a lost POST response before creating anything again.
            response = await client.get(base, headers=headers, params={"transaction_ids": transaction})
            response.raise_for_status()
            found = response.json().get("envelopeTransactionStatuses", []) + response.json().get("envelopes", [])
            external_id = next((e["envelopeId"] for e in found if e.get("envelopeId")), None)
            if not external_id:
                if created_at:
                    from ..models import now
                    if now() - created_at > timedelta(days=6):
                        raise Blocked("connector.signature_reconciliation_required")
                markup = ('<!doctype html><html><head><meta charset="utf-8"></head><body>'
                    '<pre style="white-space:pre-wrap;font:12pt Arial">' + html.escape(payload["content"]) +
                    '</pre><p>Signature: relevo_signature_1</p></body></html>')
                envelope = {"emailSubject": payload.get("title", "Document")[:100], "status": "sent", "transactionId": transaction,
                    "documents": [{"documentId": "1", "name": payload.get("title", "Document"), "fileExtension": "html",
                        "documentBase64": base64.b64encode(markup.encode()).decode()}],
                    "customFields": {"textCustomFields": [{"name": "relevo_source_sha256", "value": digest, "show": "false"}]},
                    "recipients": {"signers": [{"email": payload["signer_email"], "name": payload["signer_name"],
                        "recipientId": "1", "routingOrder": "1", "tabs": {"signHereTabs": [{"anchorString": "relevo_signature_1",
                            "anchorUnits": "pixels", "anchorXOffset": "0", "anchorYOffset": "0"}]}}]}}
                response = await client.post(base, headers=headers, json=envelope)
                response.raise_for_status()
                external_id = response.json()["envelopeId"]
            if save_receipt:
                save_receipt(external_id)
        envelope_url = base + "/" + quote(external_id, safe="")
        response = await client.get(envelope_url, headers=headers)
        response.raise_for_status()
        status = response.json().get("status")
        if status in ("declined", "voided", "deleted"):
            raise Blocked("connector.signature_" + status)
        if status != "completed":
            raise Awaiting(external_id)
        fields = await client.get(envelope_url + "/custom_fields", headers=headers)
        fields.raise_for_status()
        if not any(f.get("name") == "relevo_source_sha256" and f.get("value") == digest for f in fields.json().get("textCustomFields", [])):
            raise Blocked("connector.signature_hash_mismatch")
    return {"verified": True, "external_id": external_id, "state": "signed", "provider": "docusign", "document_sha256": digest}


async def dispatch(job, payload):
    if not settings.external_enabled:
        raise Blocked("connector.external_disabled")
    if job.operation.startswith("email."):
        return await asyncio.to_thread(send_mail, payload, job.dedupe_key)
    if job.operation == "calendar.sync":
        return await calendar(payload, job.dedupe_key, job.external_id, getattr(job, "save_receipt", None))
    if job.operation in ("access.grant", "access.revoke"):
        return await identity(payload, job.operation == "access.grant")
    if job.operation == "identity.disable":
        upn = graph_upn(payload)
        path = "users/" + quote(upn, safe="")
        user = await graph_request("GET", path + "?$select=id,accountEnabled", missing_ok=True)
        if user:
            await graph_request("PATCH", path, {"accountEnabled": False})
            await graph_request("POST", path + "/revokeSignInSessions", {})
            if (await graph_request("GET", path + "?$select=id,accountEnabled")).get("accountEnabled") is not False:
                raise RuntimeError("connector.verification_failed")
        return {"verified": True, "external_id": upn, "state": "identity_disabled"}
    if job.operation == "esign.request":
        if payload.get("provider") == "docusign":
            return await docusign(payload, job.dedupe_key, job.external_id, getattr(job, "save_receipt", None), job.created_at)
        if payload.get("provider", "adapter") != "adapter":
            raise Blocked("connector.unknown_signature_provider")
        return await signature(payload, job.dedupe_key, job.external_id, getattr(job, "save_receipt", None))
    raise Blocked("connector.unknown_operation")
