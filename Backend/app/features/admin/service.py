import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.capabilities import (
    CAPABILITIES,
    ACCOUNTING,
    BUDGET_MANAGEMENT,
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
    dependents_of,
    get_capability,
)
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    refresh_token_expiry,
)
from app.features.auth.models import AccessPreset, RefreshToken, User, UserCapability, UserRole
from app.features.auth.schemas import TokenResponse
from app.features.auth.service import _issue_tokens
from app.features.documents.models import Document

logger = logging.getLogger(__name__)


async def create_user(
    db: AsyncSession,
    email: str,
    password: str,
    full_name: str,
    role: UserRole = UserRole.USER,
    accounting_access_granted_by: uuid.UUID | None = None,
) -> User:
    existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if existing is not None:
        raise ConflictError("A user with this email already exists")
    user = User(
        id=uuid.uuid4(),
        email=email,
        hashed_password=hash_password(password),
        full_name=full_name,
        role=role,
    )
    if accounting_access_granted_by is not None and role != UserRole.SUPER_ADMIN:
        _apply_capability(user, ACCOUNTING, True, accounting_access_granted_by)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def list_users(db: AsyncSession) -> list[User]:
    result = await db.execute(select(User).order_by(User.created_at))
    return list(result.scalars().all())


async def set_user_role(db: AsyncSession, user_id: uuid.UUID, role: UserRole) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found")
    user.role = role
    await db.commit()
    await db.refresh(user)
    return user


# Legacy per-flag entry points (kept for API compatibility): thin wrappers over the generic `set_capability`.
async def set_accounting_access(db: AsyncSession, user_id: uuid.UUID, *, enabled: bool, granted_by: uuid.UUID) -> User:
    return await set_capability(db, user_id, ACCOUNTING, enabled=enabled, granted_by=granted_by)


async def set_technical_office_access(db: AsyncSession, user_id: uuid.UUID, *, enabled: bool, granted_by: uuid.UUID) -> User:
    return await set_capability(db, user_id, TECHNICAL_OFFICE, enabled=enabled, granted_by=granted_by)


async def set_daily_payments_access(db: AsyncSession, user_id: uuid.UUID, *, enabled: bool, granted_by: uuid.UUID) -> User:
    return await set_capability(db, user_id, DAILY_PAYMENTS, enabled=enabled, granted_by=granted_by)


async def set_budget_management_access(db: AsyncSession, user_id: uuid.UUID, *, enabled: bool, granted_by: uuid.UUID) -> User:
    return await set_capability(db, user_id, BUDGET_MANAGEMENT, enabled=enabled, granted_by=granted_by)


async def set_workspace_access(db: AsyncSession, user_id: uuid.UUID, *, enabled: bool, granted_by: uuid.UUID) -> User:
    return await set_capability(db, user_id, WORKSPACE, enabled=enabled, granted_by=granted_by)


async def set_user_management_access(db: AsyncSession, user_id: uuid.UUID, *, enabled: bool, granted_by: uuid.UUID) -> User:
    return await set_capability(db, user_id, USER_MANAGEMENT, enabled=enabled, granted_by=granted_by)

async def list_all_documents(
    db: AsyncSession, *, limit: int = 25, offset: int = 0, q: str | None = None
) -> tuple[list[Document], int]:
    """Server-side paginated org-wide document list; `q` filters by filename substring (ilike)."""
    filters = []
    if q:
        filters.append(Document.filename.ilike(f"%{q}%"))
    total = await db.scalar(select(func.count(Document.id)).where(*filters))
    result = await db.execute(
        select(Document).where(*filters).order_by(Document.created_at.desc()).offset(offset).limit(limit)
    )
    return list(result.scalars().all()), int(total or 0)


async def impersonate_user(
    db: AsyncSession,
    target_user_id: uuid.UUID,
    impersonator_id: uuid.UUID,
) -> TokenResponse:
    target_user = await db.get(User, target_user_id)
    if target_user is None:
        raise NotFoundError("User not found")

    imp_id = None if target_user.id == impersonator_id else impersonator_id
    access_token = create_access_token(
        user_id=target_user.id,
        role=target_user.role.value,
        impersonator_id=imp_id,
    )
    raw_refresh_token = generate_refresh_token()
    db.add(
        RefreshToken(
            user_id=target_user.id,
            token_hash=hash_token(raw_refresh_token),
            expires_at=refresh_token_expiry(),
        )
    )
    await db.commit()
    logger.info("User %s impersonated by super admin %s", target_user.id, impersonator_id)
    return TokenResponse(access_token=access_token, refresh_token=raw_refresh_token, user=target_user)


async def stop_impersonation(db: AsyncSession, impersonator_id: uuid.UUID) -> TokenResponse:
    admin_user = await db.get(User, impersonator_id)
    if admin_user is None or admin_user.role != UserRole.SUPER_ADMIN:
        raise ForbiddenError("Original impersonator not found or not a super admin")
    return await _issue_tokens(db, admin_user)

def _apply_capability(user: User, key: str, enabled: bool, granted_by: uuid.UUID) -> bool:
    """Writes one capability on `user` (grant row + mirrored legacy column); returns whether anything changed."""
    capability = get_capability(key)
    assert capability is not None
    existing = next((grant for grant in user.capability_grants if grant.capability == key and grant.scope_type is None), None)
    legacy = bool(capability.legacy_column and getattr(user, capability.legacy_column, False))
    changed = False
    if enabled:
        if existing is None:
            user.capability_grants.append(UserCapability(user_id=user.id, capability=key, granted_by=granted_by))
            changed = True
        if capability.legacy_column and not legacy:
            setattr(user, capability.legacy_column, True)
            setattr(user, f"{capability.legacy_column}_granted_by", granted_by)
            setattr(user, f"{capability.legacy_column}_granted_at", datetime.now(timezone.utc))
            changed = True
    else:
        if existing is not None:
            user.capability_grants.remove(existing)
            changed = True
        if capability.legacy_column and legacy:
            setattr(user, capability.legacy_column, False)
            setattr(user, f"{capability.legacy_column}_granted_by", None)
            setattr(user, f"{capability.legacy_column}_granted_at", None)
            changed = True
    return changed


async def set_capability(db: AsyncSession, user_id: uuid.UUID, key: str, *, enabled: bool, granted_by: uuid.UUID) -> User:
    """Grant/revoke one registry capability (core/capabilities.py). Roles that imply it can't be changed (400); a
    capability whose prerequisite is missing can't be granted (400); revoking a prerequisite revokes its dependents."""
    capability = get_capability(key)
    if capability is None:
        raise NotFoundError("Unknown capability")
    user = await db.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found")
    if capability.scoped_types:
        raise BadRequestError(f"'{capability.label}' is granted per project/team, use the grants API")
    if user.role.value in capability.implied_roles:
        raise BadRequestError(f"This role always has '{capability.label}'; it cannot be changed")
    if enabled:
        missing = [get_capability(r).label for r in capability.requires if not user.has_capability(r)]  # type: ignore[union-attr]
        if missing:
            raise BadRequestError(f"'{capability.label}' requires: {', '.join(missing)}")
    changed = _apply_capability(user, key, enabled, granted_by)
    if key == TECHNICAL_OFFICE:
        # The legacy umbrella switch continues to mean full access. Granular switches
        # can then be managed independently through the regular capability API.
        for granular_key in (
            TO_CONTRACTS_READ,
            TO_CONTRACTS_WRITE,
            TO_STATEMENTS_READ,
            TO_STATEMENTS_WRITE,
            TO_INCOMES_READ,
            TO_INCOMES_WRITE,
        ):
            changed = _apply_capability(user, granular_key, enabled, granted_by) or changed
    if not enabled:
        for dependent in dependents_of(key):
            changed = _apply_capability(user, dependent.key, False, granted_by) or changed
    if changed:
        await db.commit()
        await db.refresh(user)
        logger.info("Capability %s %s for user %s by %s", key, "granted" if enabled else "revoked", user.id, granted_by)
    return user


# ---- resource-scoped grants (e.g. read-only access to one project / one team's projects) ------------------------------

async def _scope_name(db: AsyncSession, scope_type: str | None, scope_id: uuid.UUID | None) -> str | None:
    from app.features.access_control.models import Team
    from app.features.projects.models import Project

    if scope_id is None:
        return None
    model = Team if scope_type == "team" else Project
    row = await db.get(model, scope_id)
    return row.name if row is not None else None


async def list_scoped_grants(db: AsyncSession, user_id: uuid.UUID) -> list[dict]:
    result = await db.execute(
        select(UserCapability).where(UserCapability.user_id == user_id, UserCapability.scope_type.is_not(None)).order_by(UserCapability.granted_at)
    )
    return [
        {"id": g.id, "capability": g.capability, "scope_type": g.scope_type, "scope_id": g.scope_id,
         "scope_name": await _scope_name(db, g.scope_type, g.scope_id), "granted_at": g.granted_at}
        for g in result.scalars().all()
    ]


async def add_scoped_grant(db: AsyncSession, user_id: uuid.UUID, *, capability: str, scope_type: str, scope_id: uuid.UUID, granted_by: uuid.UUID) -> list[dict]:
    cap = get_capability(capability)
    if cap is None:
        raise NotFoundError("Unknown capability")
    if scope_type not in cap.scoped_types:
        raise BadRequestError(f"'{cap.label}' can only be granted on: {', '.join(cap.scoped_types) or 'nothing (use the plain switch)'}")
    user = await db.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found")
    if user.role.value in cap.implied_roles:
        raise BadRequestError(f"This role always has '{cap.label}'; it cannot be changed")
    if await _scope_name(db, scope_type, scope_id) is None:
        raise NotFoundError("Project or team not found")
    exists = (await db.execute(select(UserCapability.id).where(
        UserCapability.user_id == user_id, UserCapability.capability == capability,
        UserCapability.scope_type == scope_type, UserCapability.scope_id == scope_id))).first()
    if exists is None:
        db.add(UserCapability(user_id=user_id, capability=capability, scope_type=scope_type, scope_id=scope_id, granted_by=granted_by))
        await db.commit()
        logger.info("Scoped capability %s on %s %s granted to %s by %s", capability, scope_type, scope_id, user_id, granted_by)
    return await list_scoped_grants(db, user_id)


async def remove_scoped_grant(db: AsyncSession, user_id: uuid.UUID, grant_id: uuid.UUID) -> list[dict]:
    grant = await db.get(UserCapability, grant_id)
    if grant is None or grant.user_id != user_id or grant.scope_type is None:
        raise NotFoundError("Grant not found")
    await db.delete(grant)
    await db.commit()
    return await list_scoped_grants(db, user_id)


# ---- presets and bulk assignment ---------------------------------------------------------------------------------------

def _validate_preset_capabilities(keys: list[str]) -> list[str]:
    ordered = [key for key in CAPABILITIES if key in set(keys)]  # registry order puts prerequisites first
    unknown = set(keys) - set(ordered)
    if unknown:
        raise BadRequestError(f"Unknown capability: {', '.join(sorted(unknown))}")
    for key in ordered:
        cap = CAPABILITIES[key]
        if cap.scoped_types:
            raise BadRequestError(f"'{cap.label}' is scoped and cannot be part of a preset")
        for required in cap.requires:
            if required not in ordered:
                raise BadRequestError(f"'{cap.label}' requires '{CAPABILITIES[required].label}' in the same preset")
    return ordered


async def list_presets(db: AsyncSession) -> list[AccessPreset]:
    return list((await db.execute(select(AccessPreset).order_by(AccessPreset.name))).scalars().all())


async def save_preset(db: AsyncSession, preset_id: uuid.UUID | None, *, name: str, description: str | None, capabilities: list[str], created_by: uuid.UUID) -> AccessPreset:
    name = name.strip()
    if not name:
        raise BadRequestError("Preset name is required")
    keys = _validate_preset_capabilities(capabilities)
    clash = (await db.execute(select(AccessPreset).where(AccessPreset.name == name))).scalar_one_or_none()
    if clash is not None and clash.id != preset_id:
        raise ConflictError("A preset with this name already exists")
    if preset_id is None:
        preset = AccessPreset(name=name, description=description, capabilities=keys, created_by=created_by)
        db.add(preset)
    else:
        preset = await db.get(AccessPreset, preset_id)
        if preset is None:
            raise NotFoundError("Preset not found")
        preset.name, preset.description, preset.capabilities = name, description, keys
    await db.commit()
    await db.refresh(preset)
    return preset


async def delete_preset(db: AsyncSession, preset_id: uuid.UUID) -> None:
    preset = await db.get(AccessPreset, preset_id)
    if preset is None:
        raise NotFoundError("Preset not found")
    await db.delete(preset)
    await db.commit()


async def apply_preset(db: AsyncSession, preset_id: uuid.UUID, user_ids: list[uuid.UUID], *, mode: str, granted_by: uuid.UUID) -> dict:
    """`add`: grant every capability of the preset. `replace`: additionally revoke the user's other plain capabilities.
    Capabilities a user's role already implies are skipped; the user running it is never touched (no self lock-out)."""
    preset = await db.get(AccessPreset, preset_id)
    if preset is None:
        raise NotFoundError("Preset not found")
    wanted = _validate_preset_capabilities(list(preset.capabilities or []))
    updated, skipped = 0, []
    for user_id in dict.fromkeys(user_ids):
        user = await db.get(User, user_id)
        if user is None or user.id == granted_by or user.role == UserRole.SUPER_ADMIN:
            skipped.append(str(user_id))
            continue
        changed = False
        for key in wanted:
            cap = CAPABILITIES[key]
            if user.role.value not in cap.implied_roles:
                changed = _apply_capability(user, key, True, granted_by) or changed
        if mode == "replace":
            for key, cap in CAPABILITIES.items():
                if key not in wanted and not cap.scoped_types and user.role.value not in cap.implied_roles:
                    changed = _apply_capability(user, key, False, granted_by) or changed
        if changed:
            await db.commit()
            await db.refresh(user)
            updated += 1
    logger.info("Preset %s applied (%s) to %d user(s) by %s", preset.name, mode, updated, granted_by)
    return {"updated": updated, "skipped": skipped}


async def bulk_set_capability(db: AsyncSession, key: str, user_ids: list[uuid.UUID], *, enabled: bool, granted_by: uuid.UUID) -> dict:
    ok, failed = 0, []
    for user_id in dict.fromkeys(user_ids):
        try:
            await set_capability(db, user_id, key, enabled=enabled, granted_by=granted_by)
            ok += 1
        except (BadRequestError, NotFoundError) as exc:
            failed.append({"user_id": str(user_id), "reason": str(exc.detail if hasattr(exc, "detail") else exc)})
    return {"updated": ok, "failed": failed}
