"""Project-level access decisions in ONE place.

Before this module the same `is_project_member(...) or leads_team(...)` combination was re-typed in ~10 handlers (REST,
WebSocket, volume reports, chat), so a rule change could miss a site. Every project-scoped "may this user ...?" question
now goes through these functions; `UserContext` keeps only the primitives (membership sets, capabilities). The matrix test
`tests/features/access_control/test_permission_matrix.py` pins the outcomes for every actor x action.

Vocabulary (see .agents/03-access-control.md):
- participate : be part of the project - project group chat, project members list, volume reports. Members, the team's
                leader(s) and org admins. NOT delegated workspace managers, NOT read-only holders.
- read        : see the project's documents/files and use it as a chat knowledge base. participate + `projects.read_all`
                for non-private projects.
- write docs / memory : delegated per-project permissions (leader/admin always).
- manage      : leader of the team or admin (privacy, members, permissions); workspace managers manage members only.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from app.core.dependencies import UserContext
    from app.features.projects.models import Project


def can_participate_in_project(context: "UserContext", project: "Project") -> bool:
    return context.leads_team(project.team_id) or context.is_project_member(project.id)


def can_read_project_content(context: "UserContext", project: "Project") -> bool:
    return can_participate_in_project(context, project) or context.reads_via_read_all(project.id)


def can_write_project_documents(context: "UserContext", project: "Project") -> bool:
    return context.has_project_permission(project.id, project.team_id, "documents")


def can_use_project_memory(context: "UserContext", project: "Project") -> bool:
    return context.has_project_permission(project.id, project.team_id, "memory")


def can_manage_project(context: "UserContext", project: "Project") -> bool:
    """Privacy switch, member permissions: the team's leader or an admin."""
    return context.leads_team(project.team_id)


def can_manage_project_members(context: "UserContext", project: "Project") -> bool:
    """Add/remove project members: manage + delegated workspace managers."""
    return context.can_manage_team(project.team_id)


def can_view_project_members(context: "UserContext", project: "Project") -> bool:
    return context.is_project_member(project.id) or context.can_manage_team(project.team_id)
