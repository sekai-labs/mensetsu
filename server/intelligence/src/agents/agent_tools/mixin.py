"""ToolsMixin assembling execution-scoped agent tools."""
from typing import Any, Callable

from langchain_core.language_models.chat_models import BaseChatModel

from src.contracts.v1 import AgentExecution

from .delegation_tools import build_delegation_tool
from .evidence_tools import build_evidence_tools
from .web_tools import build_web_tools


class ToolsMixin:
    def create_tools_for_execution(
        self,
        execution: AgentExecution,
        run_id: str,
        depth: int,
        ancestors: list[str],
        tool_call_callback: Callable[[str, str, dict[str, Any], Any, float], Any] | None = None,
        model_override: BaseChatModel | None = None,
    ) -> list[Any]:
        """Build the LangChain tools available to one agent execution.

        The returned tools close over the execution's ledger, run identity and
        delegation ancestry, so they must not be shared across executions.

        Args:
            execution: Execution record that owns saved artifacts and notes.
            run_id: Run identifier used for ledger events.
            depth: Current delegation depth of the calling agent.
            ancestors: Agent IDs on the delegation path, used for cycle checks.
            tool_call_callback: Optional observer for tool completion events.
            model_override: Optional chat model overriding the registered one.

        Returns:
            The tool callables exposed to the agent (and any helper agents).
        """
        search_calls = [0]
        helper_units: list[str] = []
        fetched_docs: dict[str, Any] = {}

        return [
            *build_web_tools(self, execution, search_calls, fetched_docs),
            *build_evidence_tools(self, execution, run_id, helper_units, fetched_docs, tool_call_callback),
            *build_delegation_tool(self, execution, run_id, depth, ancestors, model_override, helper_units),
        ]
