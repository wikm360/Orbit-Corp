"""Imports every feature's models so they register on `Base.metadata`.

Needed by Alembic autogenerate and by SQLAlchemy relationship string
resolution (e.g. `User.team_memberships` referencing `TeamMembership`),
since features never import each other's models directly.
"""

from app.features.access_control import models as _access_control_models  # noqa: F401
from app.features.auth import models as _auth_models  # noqa: F401
from app.features.branding import models as _branding_models  # noqa: F401
from app.features.budget_dashboard import models as _budget_dashboard_models  # noqa: F401
from app.features.chat import models as _chat_models  # noqa: F401
from app.features.commerce import models as _commerce_models  # noqa: F401
from app.features.daily_payments import models as _daily_payments_models  # noqa: F401
from app.features.daily_expenses import models as _daily_expenses_models  # noqa: F401
from app.features.data_lab import models as _data_lab_models  # noqa: F401
from app.features.db_connector import models as _db_connector_models  # noqa: F401
from app.features.documents import models as _documents_models  # noqa: F401
from app.features.memory import models as _memory_models  # noqa: F401
from app.features.projects import models as _projects_models  # noqa: F401
from app.features.rahkaran_backup_sync import models as _rahkaran_backup_sync_models  # noqa: F401
from app.features.usage import models as _usage_models  # noqa: F401
from app.features.volume_report import models as _volume_report_models  # noqa: F401
from app.features.technical_office import models as _technical_office_models  # noqa: F401

__all__: list[str] = []
