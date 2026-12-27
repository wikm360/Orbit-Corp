"""Deleting a project or a team, and the organization-wide read-only library that keeps their documents."""

import uuid

from sqlalchemy import func, select

from app.core.config import get_settings
from app.features.documents.models import (
    ArchiveImport,
    ArchiveImportStatus,
    Document,
    DocumentChunk,
    DocumentFolder,
    DocumentStatus,
)
from app.features.projects.models import Project


async def _register(client, email: str) -> tuple[dict, str]:
    response = await client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret"})
    body = response.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]["id"]


async def _setup(client):
    admin, _ = await _register(client, "admin@example.com")  # first user = super admin
    actors = {"admin": admin}
    ids = {}
    for name in ("leader", "member", "outsider", "ws_manager"):
        actors[name], ids[name] = await _register(client, f"{name}@example.com")
    await client.put(
        f"/api/v1/admin/users/{ids['ws_manager']}/capabilities/workspace", json={"enabled": True}, headers=admin
    )
    team_id = (await client.post("/api/v1/teams", json={"name": "T"}, headers=admin)).json()["id"]
    for name, role in (("leader", "leader"), ("member", "member")):
        await client.post(
            f"/api/v1/teams/{team_id}/members", json={"user_id": ids[name], "role": role}, headers=admin
        )
    return actors, ids, team_id


async def _project(client, admin, team_id, name: str) -> str:
    response = await client.post(f"/api/v1/teams/{team_id}/projects", json={"name": name}, headers=admin)
    return response.json()["id"]


async def _add_document(db, project_id: str, filename: str, *, path: str = "/nonexistent/x.pdf", folder_id=None):
    document = Document(
        filename=filename,
        file_path=path,
        content_type="application/pdf",
        status=DocumentStatus.READY,
        content_hash=str(uuid.uuid4()),
        embedding_model=get_settings().embedding_model,
        project_id=uuid.UUID(project_id),
        folder_id=folder_id,
    )
    db.add(document)
    await db.flush()
    db.add(
        DocumentChunk(
            document_id=document.id,
            content="متن نمونه",
            chunk_index=0,
            embedding=[0.1] * get_settings().embedding_dimensions,
            chunk_metadata={},
        )
    )
    await db.commit()
    return document.id


async def _library(db) -> Project:
    return (await db.execute(select(Project).where(Project.is_shared_library.is_(True)))).scalar_one()


async def _count(db, model, *where) -> int:
    return (await db.execute(select(func.count()).select_from(model).where(*where))).scalar_one()


async def test_only_leaders_and_admins_may_delete(client):
    actors, _, team_id = await _setup(client)
    project_id = await _project(client, actors["admin"], team_id, "P")

    for actor in ("member", "outsider", "ws_manager"):
        project = await client.delete(f"/api/v1/projects/{project_id}", headers=actors[actor])
        team = await client.delete(f"/api/v1/teams/{team_id}", headers=actors[actor])
        assert (project.status_code, team.status_code) == (403, 403), actor

    missing = str(uuid.uuid4())
    assert (await client.delete(f"/api/v1/projects/{missing}", headers=actors["admin"])).status_code == 404
    assert (await client.delete(f"/api/v1/teams/{missing}", headers=actors["admin"])).status_code == 404
    assert (await client.delete(f"/api/v1/projects/{project_id}", headers=actors["leader"])).status_code == 200


async def test_deleted_project_documents_move_to_a_library_everyone_can_only_read(client, db_session):
    actors, ids, team_id = await _setup(client)
    project_id = await _project(client, actors["admin"], team_id, "سد/خاش")
    folder = DocumentFolder(project_id=uuid.UUID(project_id), name="نقشه‌ها")
    db_session.add(folder)
    await db_session.flush()
    inner = DocumentFolder(project_id=uuid.UUID(project_id), name="سازه", parent_id=folder.id)
    db_session.add(inner)
    await db_session.commit()
    inner_id = inner.id
    root_document = await _add_document(db_session, project_id, "a.pdf")
    nested_document = await _add_document(db_session, project_id, "a.pdf", folder_id=inner_id)

    response = await client.delete(f"/api/v1/projects/{project_id}", headers=actors["leader"])
    assert response.json() == {"preserved_document_count": 2}

    db_session.expire_all()
    library = await _library(db_session)
    library_id = str(library.id)
    nested = await db_session.get(Document, nested_document)
    root = await db_session.get(Document, root_document)
    assert str(nested.project_id) == str(root.project_id) == library_id
    nested_folder = await db_session.get(DocumentFolder, nested.folder_id)
    middle = await db_session.get(DocumentFolder, nested_folder.parent_id)
    archive = await db_session.get(DocumentFolder, middle.parent_id)
    assert (nested_folder.name, middle.name) == ("سازه", "نقشه‌ها")
    assert archive.id == root.folder_id and archive.parent_id is None and archive.name.startswith("سد／خاش")
    assert await _count(db_session, DocumentChunk) == 2

    # Everyone reads it, nobody (not even a super admin) writes to it.
    for actor in ("admin", "outsider"):
        mine = (await client.get("/api/v1/projects/mine", headers=actors[actor])).json()
        entry = next(p for p in mine if p["id"] == library_id)
        assert (entry["is_shared_library"], entry["access"], entry["my_permissions"]) == (True, "read_only", [])
        listing = await client.get(f"/api/v1/projects/{library_id}/documents", headers=actors[actor])
        assert listing.status_code == 200 and len(listing.json()) == 2, actor
    url = f"/api/v1/projects/{library_id}"
    admin = actors["admin"]
    assert (await client.delete(f"{url}/documents/{root_document}", headers=admin)).status_code == 403
    assert (await client.post(f"{url}/folders", json={"name": "x"}, headers=admin)).status_code == 403
    assert (await client.delete(url, headers=admin)).status_code == 403
    assert (
        await client.post(f"{url}/members", json={"user_id": ids["outsider"]}, headers=admin)
    ).status_code == 403

    # The internal container never shows up in team or project administration.
    teams = (await client.get("/api/v1/teams", headers=admin)).json()
    assert [t["id"] for t in teams] == [team_id]
    projects = (await client.get("/api/v1/admin/projects", headers=admin)).json()
    assert library_id not in [p["id"] for p in projects]
    system_team = str(library.team_id)
    assert (await client.delete(f"/api/v1/teams/{system_team}", headers=admin)).status_code == 403
    assert (
        await client.post(f"/api/v1/teams/{system_team}/projects", json={"name": "y"}, headers=admin)
    ).status_code == 403


async def test_deleting_without_preserving_removes_documents_and_files(client, db_session, tmp_path):
    actors, _, team_id = await _setup(client)
    project_id = await _project(client, actors["admin"], team_id, "P")
    stored = tmp_path / "stored.pdf"
    stored.write_bytes(b"%PDF-1.4")
    await _add_document(db_session, project_id, "a.pdf", path=str(stored))

    response = await client.delete(
        f"/api/v1/projects/{project_id}?preserve_documents=false", headers=actors["admin"]
    )

    assert response.json() == {"preserved_document_count": 0}
    assert await _count(db_session, Document) == 0
    assert await _count(db_session, Project) == 0
    assert not stored.exists()


async def test_deleting_a_team_preserves_every_project_and_reuses_the_library(client, db_session):
    actors, _, team_id = await _setup(client)
    admin = actors["admin"]
    first = await _project(client, admin, team_id, "A")
    second = await _project(client, admin, team_id, "B")
    await _project(client, admin, team_id, "empty")
    other_team = (await client.post("/api/v1/teams", json={"name": "U"}, headers=admin)).json()["id"]
    earlier = await _project(client, admin, other_team, "A")
    for project_id in (first, second, earlier):
        await _add_document(db_session, project_id, "same.pdf")
    await client.delete(f"/api/v1/projects/{earlier}", headers=admin)

    response = await client.delete(f"/api/v1/teams/{team_id}", headers=actors["leader"])

    assert response.json() == {"preserved_document_count": 2, "deleted_project_count": 3}
    db_session.expire_all()
    library = await _library(db_session)
    assert await _count(db_session, Document, Document.project_id == library.id) == 3
    assert await _count(db_session, Project) == 1
    assert [t["id"] for t in (await client.get("/api/v1/teams", headers=admin)).json()] == [other_team]


async def test_delete_waits_for_a_running_archive_extraction(client, db_session):
    actors, _, team_id = await _setup(client)
    project_id = await _project(client, actors["admin"], team_id, "P")
    db_session.add(
        ArchiveImport(project_id=uuid.UUID(project_id), filename="a.zip", status=ArchiveImportStatus.EXTRACTING)
    )
    await db_session.commit()

    assert (await client.delete(f"/api/v1/projects/{project_id}", headers=actors["admin"])).status_code == 409
    assert (await client.delete(f"/api/v1/teams/{team_id}", headers=actors["admin"])).status_code == 409
