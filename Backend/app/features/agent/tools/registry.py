import json
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import UserContext
from app.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.features.agent.schemas import ToolExecutionResult
from app.features.agent.tools.accounting_tools import (
    AskAccountingDbTool,
    ComputeAccountingResultTool,
    InspectAccountingResultTool,
    PresentAccountingResultTool,
)
from app.features.agent.tools.base import BaseTool
from app.features.agent.tools.document_tools import (
    GetDocumentInfoTool,
    ReadDocumentPagesTool,
    ReadEntireDocumentTool,
    SearchKnowledgeBaseTool,
    ViewDocumentPageTool,
)
from app.features.agent.tools.excel_tools import CreateExcelFileTool, ReadExcelFileTool
from app.features.agent.tools.folder_tools import BrowseFolderTool
from app.features.agent.tools.memory_tools import RecallProjectInsightsTool, RememberProjectInsightTool
from app.features.agent.tools.project_tools import (
    GetCurrentChatAttachmentsTool,
    ListUserProjectsTool,
)
from app.features.agent.tools.spreadsheet_tools import DescribeSpreadsheetTool, QuerySpreadsheetTool
from app.features.chat.models import Conversation

logger = logging.getLogger(__name__)


class ToolRegistry:
    """Holds every tool the agent may call and dispatches by name.

    A tool failure - a permission error, a bad argument, an unexpected
    exception - is always turned into a plain-text result here rather than
    propagated, so one bad tool call can't kill the turn or drop the
    websocket/SSE connection; the model just sees why it failed and can try
    something else.
    """

    def __init__(self, tools: list[BaseTool]):
        self._tools: dict[str, BaseTool] = {tool.name: tool for tool in tools}

    def to_openai_tools(
        self,
        context: UserContext | None = None,
        conversation: Conversation | None = None,
    ) -> list[dict]:
        return [
            tool.to_openai_tool()
            for tool in self._tools.values()
            if tool.is_available_for(context, conversation)
        ]

    async def dispatch(
        self,
        name: str,
        arguments_json: str,
        *,
        db: AsyncSession,
        context: UserContext,
        conversation: Conversation,
    ) -> ToolExecutionResult:
        tool = self._tools.get(name)
        if tool is None:
            return ToolExecutionResult(text=f"Unknown tool: '{name}'")

        if not tool.is_available_for(context, conversation):
            return ToolExecutionResult(text="Permission Denied: You do not have access to this tool.")

        try:
            arguments = json.loads(arguments_json) if arguments_json else {}
        except (json.JSONDecodeError, TypeError):
            return ToolExecutionResult(text=f"Invalid arguments for tool '{name}': not valid JSON")

        try:
            return await tool.execute(db=db, context=context, conversation=conversation, **arguments)
        except ForbiddenError:
            return ToolExecutionResult(text="Permission Denied")
        except NotFoundError as exc:
            return ToolExecutionResult(text=exc.detail)
        except BadRequestError as exc:
            return ToolExecutionResult(text=f"Invalid request: {exc.detail}")
        except TypeError as exc:
            # Most often the model passing an argument (or missing a
            # required one) that this tool's `execute` doesn't accept - a
            # schema mismatch, not a system failure.
            return ToolExecutionResult(text=f"Invalid arguments for tool '{name}': {exc}")
        except Exception:
            logger.exception("Tool '%s' failed", name)
            return ToolExecutionResult(text=f"Tool '{name}' failed unexpectedly. Try a different approach.")


def build_default_registry() -> ToolRegistry:
    tools: list[BaseTool] = [
        GetDocumentInfoTool(),
        ReadDocumentPagesTool(),
        ReadEntireDocumentTool(),
        SearchKnowledgeBaseTool(),
        DescribeSpreadsheetTool(),
        QuerySpreadsheetTool(),
        CreateExcelFileTool(),
        ReadExcelFileTool(),
        *([ViewDocumentPageTool()] if get_settings().agent_page_vision_enabled else []),
        ListUserProjectsTool(),
        BrowseFolderTool(),
        GetCurrentChatAttachmentsTool(),
        RecallProjectInsightsTool(),
        RememberProjectInsightTool(),
    ]
    if get_settings().rahkaran_db_enabled:
        tools.append(AskAccountingDbTool())
        tools.append(InspectAccountingResultTool())
        tools.append(PresentAccountingResultTool())
        tools.append(ComputeAccountingResultTool())
        from app.features.budget_dashboard.chat_tool import BudgetPerformanceTool

        tools.append(BudgetPerformanceTool())
    if get_settings().volume_report_enabled:
        from app.features.volume_report.chat_tool import GetVolumeReportTool

        tools.append(GetVolumeReportTool())
    return ToolRegistry(tools)
