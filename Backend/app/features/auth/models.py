import enum
import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Enum, ForeignKey, Index, String, false, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.capabilities import (
    ACCOUNTING,
    BUDGET_MANAGEMENT,
    CAPABILITIES,
    DAILY_PAYMENTS,
    TECHNICAL_OFFICE,
    TO_CONTRACTS_READ,
    TO_CONTRACTS_WRITE,
    TO_INCOMES_READ,
    TO_INCOMES_WRITE,
    TO_STATEMENTS_READ,
    TO_STATEMENTS_WRITE,
    USER_MANAGEMENT,
    WORKSPACE,
)
from app.core.database import Base


class UserRole(str, enum.Enum):
    """Global, org-wide role. Team-scoped leadership is a separate concept,
    see `TeamMembership.role` in `access_control.models`."""

    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    USER = "user"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=True)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role", values_callable=lambda enum_cls: [e.value for e in enum_cls]),
        default=UserRole.USER,
        nullable=False,
    )
    # Delegated by a super admin: lets this user use the Rahkaran accounting tools. Independent of `role` (a plain
    # user can hold it, an admin can lack it); super admins always have access whatever this says.
    accounting_access: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    accounting_access_granted_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    accounting_access_granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    technical_office_access: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    technical_office_access_granted_by: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    technical_office_access_granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Delegated by a super admin: lets this user use the daily-payments (پرداختی‌های روزانه) feature. Fully independent
    # of `accounting_access`; super admins always have access whatever this says.
    daily_payments_access: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    daily_payments_access_granted_by: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    daily_payments_access_granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Delegated by a super admin: can upload and approve company budget versions.
    budget_management_access: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    budget_management_access_granted_by: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    budget_management_access_granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Delegated by a super admin: lets this user manage plain-user accounts (create, change email, reset password, delete)
    # via /user-management, without any other admin power. Super admins always have it.
    user_management_access: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    user_management_access_granted_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    user_management_access_granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Delegated by a super admin: lets this user administer teams and projects (create them, manage team/project members and
    # project permissions) without being an org admin. Never grants read access to project content. Admins always have it.
    workspace_access: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    workspace_access_granted_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    workspace_access_granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Token quota (see features/usage): `token_limit` NULL = unlimited; `tokens_used` counts the current period, which a
    # reset restarts (`token_period_start`). Super admins are never limited whatever these say.
    token_limit: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    tokens_used: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default=text("0"))
    token_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    token_limit_set_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    token_limit_set_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Dollar quota (features/usage/quota.py), micro-USD. NULL override = follow the role's plan; `quota_unlimited` = no cap.
    quota_five_hour_override: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    quota_weekly_override: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    quota_monthly_override: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    quota_unlimited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Effective access flags: role-implied, an explicit capability grant, or (transition) the legacy column.
    @property
    def has_accounting_access(self) -> bool:
        return self.has_capability(ACCOUNTING)

    @property
    def has_technical_office_access(self) -> bool:
        return self.has_capability(TECHNICAL_OFFICE) or any(
            self.has_capability(key)
            for key in (
                TO_CONTRACTS_READ,
                TO_CONTRACTS_WRITE,
                TO_STATEMENTS_READ,
                TO_STATEMENTS_WRITE,
                TO_INCOMES_READ,
                TO_INCOMES_WRITE,
            )
        )

    @property
    def has_daily_payments_access(self) -> bool:
        return self.has_capability(DAILY_PAYMENTS)

    @property
    def has_budget_management_access(self) -> bool:
        return self.has_capability(BUDGET_MANAGEMENT)

    @property
    def has_user_management_access(self) -> bool:
        return self.has_capability(USER_MANAGEMENT)

    @property
    def has_workspace_access(self) -> bool:
        return self.has_capability(WORKSPACE)

    def has_capability(self, key: str) -> bool:
        """Effective capability (core/capabilities.py): implied by the role, explicitly granted, or - while the legacy
        columns still exist - set on the legacy `users.*_access` column."""
        capability = CAPABILITIES.get(key)
        if capability is None:
            return False
        if self.role.value in capability.implied_roles:
            return True
        # A user object that never went through a query (built in memory) has no loaded grants: reading the relationship
        # would lazy-load inside async code, so only consult it when it is actually loaded.
        if "capability_grants" in self.__dict__ and any(grant.capability == key and grant.scope_type is None for grant in self.capability_grants):
            return True
        return bool(capability.legacy_column and getattr(self, capability.legacy_column, False))

    @property
    def capability_keys(self) -> list[str]:
        return sorted(key for key in CAPABILITIES if self.has_capability(key))

    @property
    def is_impersonated(self) -> bool:
        return getattr(self, "_impersonator", None) is not None

    @property
    def impersonator_email(self) -> str | None:
        imp = getattr(self, "_impersonator", None)
        return imp.email if imp else None

    team_memberships: Mapped[list["TeamMembership"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        foreign_keys="TeamMembership.user_id",
    )
    # Always loaded with the user: every request needs the effective capabilities (one extra IN query, no lazy IO).
    capability_grants: Mapped[list["UserCapability"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", foreign_keys="UserCapability.user_id"
    )


class UserCapability(Base):
    """One explicit grant of a registry capability (core/capabilities.py) to a user. `scope_type/scope_id` are NULL for a
    plain switch and set for resource-scoped grants (e.g. read-only access to one project or one team's projects)."""

    __tablename__ = "user_capabilities"
    __table_args__ = (
        Index(
            "uq_user_capability_scope",
            "user_id",
            "capability",
            text("coalesce(scope_type, '')"),
            text("coalesce(scope_id, '00000000-0000-0000-0000-000000000000'::uuid)"),
            unique=True,
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    capability: Mapped[str] = mapped_column(String(64), nullable=False)
    scope_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    scope_id: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    granted_by: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AccessPreset(Base):
    """A named bundle of (unscoped) capabilities an admin can apply to many users at once."""

    __tablename__ = "access_presets"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    capabilities: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RefreshToken(Base):
    """A long-lived credential used to mint new access tokens without re-login.

    Only its hash is stored (never the raw token), the same way passwords
    are hashed — a DB read doesn't hand out anything usable. Rotated on
    every use (see `auth.service.refresh_tokens`): reuse of an already-
    rotated token is how theft gets detected.
    """

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
