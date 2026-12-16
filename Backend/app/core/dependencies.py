from dataclasses import dataclass, field
from uuid import UUID

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from app.core.security import decode_access_token
from app.features.access_control.service import get_user_led_team_ids, get_user_team_ids
from app.features.auth.models import User, UserRole
from app.features.projects.models import Project
from app.features.projects.permissions import PROJECT_PERMISSIONS
from app.features.projects.service import get_user_project_permissions

bearer_scheme = HTTPBearer()

ADMIN_ROLES = (UserRole.SUPER_ADMIN, UserRole.ADMIN)


@dataclass
class UserContext:
    """The authenticated user plus the org-membership info access checks need.

    Bundled here (rather than re-derived per feature) since retrieval
    filtering, chat access, and management endpoints all depend on it.
    """

    user: User
    team_ids: list[UUID] = field(default_factory=list)
    led_team_ids: list[UUID] = field(default_factory=list)
    project_ids: list[UUID] = field(default_factory=list)
    project_permissions: dict[UUID, frozenset[str]] = field(default_factory=dict)
    impersonator: User | None = None

    @property
    def id(self) -> UUID:
        return self.user.id

    @property
    def role(self) -> UserRole:
        return self.user.role

    @property
    def is_admin(self) -> bool:
        """SUPER_ADMIN or ADMIN (CEO) — org-wide privileges."""
        return self.role in ADMIN_ROLES or (self.impersonator is not None and self.impersonator.role in ADMIN_ROLES)

    @property
    def is_super_admin(self) -> bool:
        return self.role == UserRole.SUPER_ADMIN or (self.impersonator is not None and self.impersonator.role == UserRole.SUPER_ADMIN)

    @property
    def is_impersonated(self) -> bool:
        return self.impersonator is not None

    @property
    def can_use_accounting(self) -> bool:
        """The Rahkaran accounting tools: super admins always, anyone else only when a super admin granted it."""
        return self.user.has_accounting_access

    @property
    def can_use_daily_payments(self) -> bool:
        """The daily-payments feature: super admins always, anyone else only when a super admin granted it (independent
        of `can_use_accounting`)."""
        return self.user.has_daily_payments_access

    @property
    def can_manage_budgets(self) -> bool:
        return self.user.has_budget_management_access and self.user.has_accounting_access

    @property
    def manages_workspace(self) -> bool:
        """Team/project administration: admins, or a user a super admin delegated it to. This is *management* only — it
        deliberately does not feed `leads_team`/`is_project_member`, so it never opens project documents, chats or memory."""
        return self.user.has_workspace_access

    def can_manage_team(self, team_id: UUID) -> bool:
        return self.manages_workspace or team_id in self.led_team_ids

    def leads_team(self, team_id: UUID) -> bool:
        return self.is_admin or team_id in self.led_team_ids

    def is_project_member(self, project_id: UUID) -> bool:
        return self.is_admin or project_id in self.project_ids

    def project_permission_set(self, project_id: UUID, team_id: UUID) -> frozenset[str]:
        """Effective delegated permissions: everything for admins/the team's leader, else what the membership grants."""
        if self.leads_team(team_id):
            return frozenset(PROJECT_PERMISSIONS)
        return self.project_permissions.get(project_id, frozenset())

    def has_project_permission(self, project_id: UUID, team_id: UUID, permission: str) -> bool:
        return permission in self.project_permission_set(project_id, team_id)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = payload.get("sub")
        impersonator_id = payload.get("impersonator_id")
    except jwt.PyJWTError as exc:
        raise UnauthorizedError() from exc

    if user_id is None:
        raise UnauthorizedError()

    result = await db.execute(select(User).where(User.id == UUID(user_id)))
    user = result.scalar_one_or_none()
    if user is None:
        raise UnauthorizedError()

    if impersonator_id:
        try:
            imp_result = await db.execute(select(User).where(User.id == UUID(impersonator_id)))
            imp_user = imp_result.scalar_one_or_none()
            if imp_user and imp_user.role == UserRole.SUPER_ADMIN:
                user._impersonator = imp_user
        except Exception:
            pass

    return user


async def get_current_user_context(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserContext:
    team_ids = await get_user_team_ids(db, user.id)
    led_team_ids = await get_user_led_team_ids(db, user.id)
    project_permissions = await get_user_project_permissions(db, user.id)
    return UserContext(
        user=user,
        team_ids=team_ids,
        led_team_ids=led_team_ids,
        project_ids=list(project_permissions),
        project_permissions=project_permissions,
        impersonator=getattr(user, "_impersonator", None),
    )


def require_role(*roles: UserRole):
    """Dependency factory: only users whose global role is one of `roles`."""

    async def _dependency(user: User = Depends(get_current_user)) -> User:
        impersonator = getattr(user, "_impersonator", None)
        if user.role not in roles and (impersonator is None or impersonator.role not in roles):
            raise ForbiddenError("You do not have permission to perform this action")
        return user

    return _dependency


require_super_admin = require_role(UserRole.SUPER_ADMIN)
require_admin = require_role(*ADMIN_ROLES)


async def require_accounting_access(user: User = Depends(get_current_user)) -> User:
    """Holders of the delegated accounting permission (and super admins)."""
    if not user.has_accounting_access:
        raise ForbiddenError("Accounting access is required for this action")
    return user

async def require_technical_office_access(user: User = Depends(get_current_user)) -> User:
    if not user.has_technical_office_access:
        raise ForbiddenError("Technical office access is required for this action")
    return user


async def require_daily_payments_access(user: User = Depends(get_current_user)) -> User:
    """Holders of the delegated daily-payments permission (and super admins). Independent of accounting access."""
    if not user.has_daily_payments_access:
        raise ForbiddenError("Daily-payments access is required for this action")
    return user


async def require_budget_management_access(user: User = Depends(get_current_user)) -> User:
    if not user.has_budget_management_access or not user.has_accounting_access:
        raise ForbiddenError("Budget management access is required")
    return user


async def require_user_management_access(user: User = Depends(get_current_user)) -> User:
    """Holders of the delegated user-management permission (and super admins)."""
    if not user.has_user_management_access:
        raise ForbiddenError("User-management access is required for this action")
    return user


async def require_accounting_admin(user: User = Depends(get_current_user)) -> User:
    """Organisation oversight of accounting activity: an admin who also holds the accounting permission."""
    if user.role not in ADMIN_ROLES or not user.has_accounting_access:
        raise ForbiddenError("Admin role with accounting access is required for this action")
    return user


async def require_workspace_manager(
    context: UserContext = Depends(get_current_user_context),
) -> UserContext:
    """Admins and holders of the delegated workspace permission (create teams, list all teams, user directory)."""
    if not context.manages_workspace:
        raise ForbiddenError("Workspace-management access is required for this action")
    return context


def forbid_self_grant(context: UserContext, team_id: UUID, target_user_id: UUID) -> None:
    """A delegated manager must not be able to put themselves into a team/project (or raise their own project
    permissions): that would turn a management permission into read access to content. Real leaders/admins are unaffected."""
    if target_user_id == context.id and not context.leads_team(team_id):
        raise ForbiddenError("You cannot grant yourself access; ask a team leader or an admin")


async def require_team_workspace_manager(
    team_id: UUID,
    context: UserContext = Depends(get_current_user_context),
) -> UserContext:
    """Like `require_team_manager`, plus delegated workspace managers (membership/project administration only)."""
    if not context.can_manage_team(team_id):
        raise ForbiddenError("Team leader or workspace-management privileges required")
    return context


async def require_project_membership_manager(
    project_id: UUID,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
) -> Project:
    """Project *membership* administration (members, delegated permissions): leader, admin or workspace manager.
    Documents/memory keep `require_project_manager` / `require_project_permission`."""
    project = await db.get(Project, project_id)
    if project is None:
        raise NotFoundError("Project not found")
    if not context.can_manage_team(project.team_id):
        raise ForbiddenError("Team leader or workspace-management privileges required")
    return project


async def require_team_manager(
    team_id: UUID,
    context: UserContext = Depends(get_current_user_context),
) -> UserContext:
    """Team leader (of this team) or org admin — can manage team membership/projects."""
    if not context.leads_team(team_id):
        raise ForbiddenError("Team leader or admin privileges required")
    return context


async def require_project_manager(
    project_id: UUID,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
) -> Project:
    """Leader of the project's parent team, or org admin — can manage project membership/documents."""
    project = await db.get(Project, project_id)
    if project is None:
        raise NotFoundError("Project not found")
    if not context.leads_team(project.team_id):
        raise ForbiddenError("Team leader or admin privileges required")
    return project


def require_project_permission(permission: str):
    """Dependency factory: the parent team's leader, an org admin, or a project member who was granted `permission`."""

    async def _dependency(
        project_id: UUID,
        context: UserContext = Depends(get_current_user_context),
        db: AsyncSession = Depends(get_db),
    ) -> Project:
        project = await db.get(Project, project_id)
        if project is None:
            raise NotFoundError("Project not found")
        if not context.has_project_permission(project.id, project.team_id, permission):
            raise ForbiddenError("You do not have permission to perform this action in this project")
        return project

    return _dependency


async def require_project_access(
    project_id: UUID,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
) -> Project:
    """Any project member, the parent team's leader(s), or an org admin — read access."""
    project = await db.get(Project, project_id)
    if project is None:
        raise NotFoundError("Project not found")
    if not (context.is_project_member(project.id) or context.leads_team(project.team_id)):
        raise ForbiddenError("You are not a member of this project")
    return project
