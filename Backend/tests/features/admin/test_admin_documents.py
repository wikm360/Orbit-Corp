"""GET /admin/documents: server-side pagination + filename search (the admin page's «همه اسناد» list)."""

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.access_control.models import Team
from app.features.documents.models import Document, DocumentStatus
from app.features.projects.models import Project


async def _register(client, email):
    r = await client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def _seed_documents(db_session: AsyncSession, filenames: list[str]) -> None:
    team = Team(id=uuid.uuid4(), name="تیم اسناد")
    db_session.add(team)
    project = Project(id=uuid.uuid4(), team_id=team.id, name="پروژه اسناد")
    db_session.add(project)
    await db_session.flush()
    from datetime import datetime, timedelta, timezone

    base = datetime.now(timezone.utc) - timedelta(minutes=len(filenames))
    for index, filename in enumerate(filenames):
        db_session.add(
            Document(
                id=uuid.uuid4(),
                filename=filename,
                file_path=f"/fake/{index}.pdf",
                content_type="application/pdf",
                status=DocumentStatus.READY,
                content_hash=f"hash-{index}",
                project_id=project.id,
                created_at=base + timedelta(minutes=index),  # distinct timestamps → newest-first is deterministic
            )
        )
    await db_session.commit()


@pytest.mark.asyncio
async def test_documents_pagination_and_search(client, db_session):
    root = await _register(client, "docs-root@example.com")  # first user = super admin
    await _seed_documents(db_session, [f"گزارش-{n:02d}.pdf" for n in range(7)])

    page = (await client.get("/api/v1/admin/documents?limit=3", headers=root)).json()
    assert page["total"] == 7
    assert len(page["items"]) == 3
    # newest first
    assert [item["filename"] for item in page["items"]] == ["گزارش-06.pdf", "گزارش-05.pdf", "گزارش-04.pdf"]

    second = (await client.get("/api/v1/admin/documents?limit=3&offset=3", headers=root)).json()
    assert [item["filename"] for item in second["items"]] == ["گزارش-03.pdf", "گزارش-02.pdf", "گزارش-01.pdf"]

    last = (await client.get("/api/v1/admin/documents?limit=3&offset=6", headers=root)).json()
    assert [item["filename"] for item in last["items"]] == ["گزارش-00.pdf"]

    hit = (await client.get("/api/v1/admin/documents?q=گزارش-02", headers=root)).json()
    assert hit["total"] == 1 and hit["items"][0]["filename"] == "گزارش-02.pdf"

    miss = (await client.get("/api/v1/admin/documents?q=ندارد", headers=root)).json()
    assert miss["total"] == 0 and miss["items"] == []


@pytest.mark.asyncio
async def test_documents_endpoint_rejects_bad_params(client):
    root = await _register(client, "docs-root2@example.com")
    assert (await client.get("/api/v1/admin/documents?limit=0", headers=root)).status_code == 422
    assert (await client.get("/api/v1/admin/documents?limit=1000", headers=root)).status_code == 422
    assert (await client.get("/api/v1/admin/documents?offset=-1", headers=root)).status_code == 422
