"""Test helper: give a user the capability that opens the volume-report module."""

import uuid

from app.core.capabilities import VOLUME_REPORTS
from app.features.auth.models import User, UserCapability
from app.core.database import async_session_factory


async def grant_volume_reports(user_id: str) -> None:
    async with async_session_factory() as db:
        user = await db.get(User, uuid.UUID(user_id))
        if not user.has_capability(VOLUME_REPORTS):
            db.add(UserCapability(user_id=user.id, capability=VOLUME_REPORTS))
            await db.commit()
