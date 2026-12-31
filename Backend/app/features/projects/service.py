import uuid

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.features.access_control.models import Team, TeamMembership
from app.features.access_control.service import is_team_member
from app.features.auth.models import User
from app.features.projects.models import Project, ProjectMembership
from app.features.projects.permissions import PROJECT_PERMISSIONS
from app.features.documents.models import ArchiveImport, ArchiveImportStatus, Document, DocumentFolder


async def get_project(db: AsyncSession, project_id: uuid.UUID) -> Project:
    project = await db.get(Project, project_id)
    if project is None:
        raise NotFoundError("Project not found")
    return project


async def list_team_projects(db: AsyncSession, team_id: uuid.UUID) -> list[Project]:
    result = await db.execute(
        select(Project).where(Project.team_id == team_id).order_by(Project.name)
    )
    return list(result.scalars().all())


async def list_user_projects(db: AsyncSession, user_id: uuid.UUID) -> list[Project]:
    result = await db.execute(
        select(Project)
        .join(ProjectMembership, ProjectMembership.project_id == Project.id)
        .join(
            TeamMembership,
            and_(TeamMembership.team_id == Project.team_id, TeamMembership.user_id == user_id),
        )
        .where(ProjectMembership.user_id == user_id)
        .order_by(Project.name)
    )
    return list(result.scalars().all())


async def get_user_project_ids(db: AsyncSession, user_id: uuid.UUID) -> list[uuid.UUID]:
    # Joined against team membership so a stale project membership can never
    # outlive the user's place in the project's team.
    result = await db.execute(
        select(ProjectMembership.project_id)
        .join(Project, Project.id == ProjectMembership.project_id)
        .join(
            TeamMembership,
            and_(TeamMembership.team_id == Project.team_id, TeamMembership.user_id == user_id),
        )
        .where(ProjectMembership.user_id == user_id)
    )
    return [row[0] for row in result.all()]


async def get_user_project_permissions(db: AsyncSession, user_id: uuid.UUID) -> dict[uuid.UUID, frozenset[str]]:
    """Project id -> delegated permissions, for every project the user effectively belongs to (same join as above)."""
    result = await db.execute(
        select(ProjectMembership.project_id, ProjectMembership.permissions)
        .join(Project, Project.id == ProjectMembership.project_id)
        .join(
            TeamMembership,
            and_(TeamMembership.team_id == Project.team_id, TeamMembership.user_id == user_id),
        )
        .where(ProjectMembership.user_id == user_id)
    )
    return {project_id: frozenset(permissions or []) for project_id, permissions in result.all()}


async def set_member_permissions(
    db: AsyncSession, project_id: uuid.UUID, user_id: uuid.UUID, permissions: list[str]
) -> ProjectMembership:
    unknown = sorted(set(permissions) - set(PROJECT_PERMISSIONS))
    if unknown:
        raise BadRequestError(f"Unknown permission(s): {', '.join(unknown)}")
    result = await db.execute(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project_id, ProjectMembership.user_id == user_id
        )
    )
    membership = result.scalar_one_or_none()
    if membership is None:
        raise NotFoundError("Membership not found")
    membership.permissions = [p for p in PROJECT_PERMISSIONS if p in set(permissions)]  # canonical order, no duplicates
    await db.commit()
    await db.refresh(membership)
    return membership


async def is_project_member(db: AsyncSession, user_id: uuid.UUID, project_id: uuid.UUID) -> bool:
    result = await db.execute(
        select(ProjectMembership.id).where(
            ProjectMembership.user_id == user_id, ProjectMembership.project_id == project_id
        )
    )
    return result.scalar_one_or_none() is not None


async def create_project(
    db: AsyncSession,
    team_id: uuid.UUID,
    name: str,
    description: str | None,
    created_by: uuid.UUID,
    add_creator: bool = True,
    is_private: bool = False,
) -> Project:
    existing = await db.execute(
        select(Project).where(Project.team_id == team_id, Project.name == name)
    )
    if existing.scalar_one_or_none() is not None:
        raise ConflictError("A project with this name already exists in this team")

    project = Project(team_id=team_id, name=name, description=description, created_by=created_by, is_private=is_private)
    db.add(project)
    await db.commit()
    await db.refresh(project)

    # The creator (a team leader or admin) automatically gets access to what they made. A delegated workspace manager
    # does not: management must never double as access to the project's content.
    if add_creator:
        db.add(ProjectMembership(project_id=project.id, user_id=created_by, added_by=created_by))
        await db.commit()
    return project


async def list_project_members(
    db: AsyncSession, project_id: uuid.UUID
) -> list[tuple[User, ProjectMembership]]:
    result = await db.execute(
        select(User, ProjectMembership)
        .join(ProjectMembership, ProjectMembership.user_id == User.id)
        .where(ProjectMembership.project_id == project_id)
        .order_by(ProjectMembership.created_at)
    )
    return [(user, membership) for user, membership in result.all()]


async def add_project_member(
    db: AsyncSession, project_id: uuid.UUID, user_id: uuid.UUID, added_by: uuid.UUID
) -> ProjectMembership:
    project = await get_project(db, project_id)
    if not await is_team_member(db, user_id, project.team_id):
        raise BadRequestError("The user must belong to the project's team before joining the project")

    existing = await db.execute(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project_id, ProjectMembership.user_id == user_id
        )
    )
    membership = existing.scalar_one_or_none()
    if membership is not None:
        return membership

    membership = ProjectMembership(project_id=project_id, user_id=user_id, added_by=added_by)
    db.add(membership)
    await db.commit()
    await db.refresh(membership)
    return membership


async def remove_project_member(db: AsyncSession, project_id: uuid.UUID, user_id: uuid.UUID) -> None:
    result = await db.execute(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project_id, ProjectMembership.user_id == user_id
        )
    )
    membership = result.scalar_one_or_none()
    if membership is None:
        raise NotFoundError("Membership not found")
    await db.delete(membership)
    await db.commit()


async def list_projects_by_ids(db: AsyncSession, project_ids) -> list[Project]:
    if not project_ids:
        return []
    result = await db.execute(select(Project).where(Project.id.in_(list(project_ids))).order_by(Project.name))
    return list(result.scalars().all())


async def set_project_privacy(db: AsyncSession, project: Project, is_private: bool) -> Project:
    project.is_private = is_private
    await db.commit()
    await db.refresh(project)
    return project


async def _shared_document_library(db: AsyncSession) -> Project:
    # Serialize first-time creation across concurrent project deletions.
    await db.execute(select(func.pg_advisory_xact_lock(7_204_002)))
    result = await db.execute(select(Project).where(Project.is_shared_library.is_(True)).limit(1))
    library = result.scalar_one_or_none()
    if library is not None:
        return library

    team_result = await db.execute(select(Team).where(Team.name == "__orbit_shared_document_library__", Team.is_system.is_(True)).limit(1))
    team = team_result.scalar_one_or_none()
    if team is None:
        team = Team(
            name="__orbit_shared_document_library__",
            description="Internal container for documents retained from deleted projects.",
            created_by=None,
            is_system=True,
        )
        db.add(team)
        await db.flush()

    library = Project(
        team_id=team.id,
        name="کتابخانه",
        description="اسنادی که هنگام حذف پروژهٔ مبدأ نگه داشته شده‌اند.",
        created_by=None,
        is_private=False,
        is_shared_library=True,
    )
    db.add(library)
    await db.flush()
    return library


async def _preserve_project_documents(db: AsyncSession, project: Project, library: Project) -> int:
    count_result = await db.execute(select(func.count(Document.id)).where(Document.project_id == project.id))
    document_count = int(count_result.scalar_one() or 0)
    if not document_count:
        return 0

    # Keep the original folder tree under a uniquely named library folder. This preserves duplicate filenames
    # that were valid in separate source folders, while moving only document ownership (never chunks/files).
    archive_name = project.name.replace("/", "／").replace("\\", "＼")[:220]
    root_folder = DocumentFolder(
        project_id=library.id,
        parent_id=None,
        name=f"{archive_name} · {str(project.id)[:8]}",
        created_by=project.created_by,
    )
    db.add(root_folder)
    await db.flush()
    old_folders_result = await db.execute(
        select(DocumentFolder).where(DocumentFolder.project_id == project.id).order_by(DocumentFolder.created_at)
    )
    old_folders = list(old_folders_result.scalars().all())
    folder_map: dict[uuid.UUID, uuid.UUID] = {}
    pending = old_folders
    while pending:
        remaining: list[DocumentFolder] = []
        progress = False
        for old_folder in pending:
            if old_folder.parent_id is not None and old_folder.parent_id not in folder_map:
                remaining.append(old_folder)
                continue
            new_folder = DocumentFolder(
                project_id=library.id,
                parent_id=folder_map.get(old_folder.parent_id, root_folder.id),
                name=old_folder.name,
                created_by=old_folder.created_by,
            )
            db.add(new_folder)
            await db.flush()
            folder_map[old_folder.id] = new_folder.id
            progress = True
        if not progress:
            # Defensive fallback for malformed legacy parent cycles: retain the folder at the project archive root.
            for old_folder in remaining:
                new_folder = DocumentFolder(
                    project_id=library.id,
                    parent_id=root_folder.id,
                    name=f"{old_folder.name[:220]} · {str(old_folder.id)[:8]}",
                    created_by=old_folder.created_by,
                )
                db.add(new_folder)
                await db.flush()
                folder_map[old_folder.id] = new_folder.id
            break
        pending = remaining

    await db.execute(
        update(Document)
        .where(Document.project_id == project.id, Document.folder_id.is_(None))
        .values(project_id=library.id, folder_id=root_folder.id)
    )
    for old_folder_id, new_folder_id in folder_map.items():
        await db.execute(
            update(Document)
            .where(Document.project_id == project.id, Document.folder_id == old_folder_id)
            .values(project_id=library.id, folder_id=new_folder_id)
        )
    return document_count


async def _assert_no_active_archives(db: AsyncSession, project_ids: list[uuid.UUID]) -> None:
    if not project_ids:
        return
    active_archive = await db.execute(
        select(ArchiveImport.id).where(
            ArchiveImport.project_id.in_(project_ids),
            ArchiveImport.status == ArchiveImportStatus.EXTRACTING,
        ).limit(1)
    )
    if active_archive.scalar_one_or_none() is not None:
        raise ConflictError("Wait for archive extraction to finish before deleting this project or team")


async def delete_project(db: AsyncSession, project: Project, *, preserve_documents: bool) -> int:
    """Delete a project and return the number of documents moved to the shared library."""
    await _assert_no_active_archives(db, [project.id])
    document_count_result = await db.execute(
        select(func.count(Document.id)).where(Document.project_id == project.id)
    )
    document_count = int(document_count_result.scalar_one() or 0)
    if preserve_documents and document_count:
        library = await _shared_document_library(db)
        await _preserve_project_documents(db, project, library)
    elif document_count:
        from app.features.documents import service as document_service

        ids_result = await db.execute(select(Document.id).where(Document.project_id == project.id))
        for document_id in ids_result.scalars().all():
            await document_service.delete_document(db, document_id)

    await db.delete(project)
    await db.commit()
    return document_count if preserve_documents else 0


async def delete_team(db: AsyncSession, team: Team, *, preserve_documents: bool) -> tuple[int, int]:
    """Delete a team and all its projects; optionally retain their documents in the shared library."""
    projects_result = await db.execute(select(Project).where(Project.team_id == team.id).order_by(Project.created_at))
    projects = list(projects_result.scalars().all())
    project_ids = [project.id for project in projects]
    await _assert_no_active_archives(db, project_ids)

    preserved_count = 0
    if preserve_documents:
        counts_result = await db.execute(
            select(Project.id, func.count(Document.id))
            .outerjoin(Document, Document.project_id == Project.id)
            .where(Project.id.in_(project_ids))
            .group_by(Project.id)
        ) if project_ids else None
        document_counts = {project_id: int(count or 0) for project_id, count in counts_result.all()} if counts_result else {}
        if any(document_counts.values()):
            library = await _shared_document_library(db)
            for project in projects:
                if document_counts.get(project.id, 0):
                    preserved_count += await _preserve_project_documents(db, project, library)
    else:
        from app.features.documents import service as document_service

        ids_result = await db.execute(
            select(Document.id).where(Document.project_id.in_(project_ids))
        ) if project_ids else None
        if ids_result is not None:
            for document_id in ids_result.scalars().all():
                await document_service.delete_document(db, document_id)

    await db.delete(team)
    await db.commit()
    return preserved_count, len(projects)


async def manages_any_project(db: AsyncSession, led_team_ids: list[uuid.UUID], memory_project_ids: list[uuid.UUID]) -> bool:
    """Is there a writable project of a led team, or one where the user holds the `memory` permission?"""
    if not led_team_ids and not memory_project_ids:
        return False
    found = await db.execute(
        select(Project.id)
        .where(Project.is_shared_library.is_(False), or_(Project.team_id.in_(led_team_ids), Project.id.in_(memory_project_ids)))
        .limit(1)
    )
    return found.first() is not None
