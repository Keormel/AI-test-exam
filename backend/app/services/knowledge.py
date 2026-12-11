"""Retrieve only approved policy versions; include exact, stable passage references."""
import re
from sqlalchemy import select
from ..models import KnowledgeVersion
from .catalog import strip_accents


def passages(text):
    chunks = []
    current = ""
    for paragraph in text.splitlines():
        if len(current) + len(paragraph) > 1000 and current:
            chunks.append(current.strip())
            current = ""
        while len(paragraph) > 1000:
            if current:
                chunks.append(current.strip())
                current = ""
            chunks.append(paragraph[:1000])
            paragraph = paragraph[1000:]
        current += paragraph + "\n"
    if current.strip():
        chunks.append(current.strip())
    return chunks


def retrieve(db, query, role, limit=5):
    words = set(re.findall(r"\w{3,}", strip_accents(query)))
    scored = []
    for policy in db.scalars(select(KnowledgeVersion).where(KnowledgeVersion.status == "approved")):
        if policy.audience == "staff" and role == "employee":
            continue
        for index, passage in enumerate(passages(policy.text), 1):
            hay = strip_accents(policy.title + " " + passage)
            score = sum(1 for w in words if w in hay)
            if score:
                scored.append((score, policy.id, index, {"id": f"K{policy.id}:{index}", "policy_id": policy.id,
                    "title": policy.title, "version": policy.version, "section": index, "text": passage,
                    "href": f"/knowledge?source={policy.id}&section={index}"}))
    scored.sort(key=lambda row: (-row[0], -row[1], row[2]))
    return [row[3] for row in scored[:limit]]
