"""Autonomous agent runtime class and singleton."""
import asyncio
import contextlib
import logging
import os
from datetime import datetime, timezone
from typing import Callable

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from src.agents.agent_tools import (
    ToolsMixin,
)
from src.agents.prompt_builder import (
    UNTRUSTED_INPUT_KEY_LABELS,  # noqa: F401
    contain_untrusted_model_inputs,  # noqa: F401
)
from src.agents.runtime_support import (
    LLM_REQUEST_TIMEOUT_S,
    current_ledger_var,
    current_llm_config_var,
    current_model_factory_var,
    has_explicit_llm_config,
)
from src.contracts.v1 import (
    AgentExecution,
    Delegation,
)
from src.fetcher.search_engine import AgentSearchEngine
from src.orchestration.ledger import SurrealLedgerRepository

from .advisor_gate import AdvisorGateMixin
from .final_review import FinalReviewMixin
from .loop import RuntimeLoopMixin

logger = logging.getLogger("mensetsu.agents.runtime")

class AutonomousAgentRuntime(AdvisorGateMixin, FinalReviewMixin, RuntimeLoopMixin, ToolsMixin):
    def __init__(
        self,
        ledger: SurrealLedgerRepository | None = None,
        default_ledger: SurrealLedgerRepository | None = None,
    ):
        """Initialize the runtime with an optional ledger and no model factory.

        Args:
            ledger: Ledger repository to use as the fallback.
            default_ledger: Alternative fallback used when ``ledger`` is omitted.
        """
        self._default_ledger = ledger or default_ledger or SurrealLedgerRepository()
        self._global_model_factory: Callable[[], BaseChatModel] | None = None
        self._search_engine: AgentSearchEngine | None = None

    @property
    def ledger(self) -> SurrealLedgerRepository:
        """Return the ledger bound to the current context, else the default.

        Returns:
            The context-local ledger when one is set; otherwise the runtime's
            default repository.
        """
        ctx_ledger = current_ledger_var.get()
        return ctx_ledger if ctx_ledger is not None else self._default_ledger

    def set_model_factory(self, factory: Callable[[], BaseChatModel] | None) -> None:
        """Install a chat-model factory used instead of router resolution.

        The factory is also published through the context variable so nested
        calls in the current context observe the same override.

        Args:
            factory: Zero-argument model factory, or ``None`` to clear it.
        """
        self._global_model_factory = factory
        current_model_factory_var.set(factory)

    def set_search_engine(self, engine: AgentSearchEngine | None) -> None:
        """Override the search engine used by agent tools.

        Args:
            engine: Search engine instance, or ``None`` to lazily create one.
        """
        self._search_engine = engine

    def get_search_engine(self) -> AgentSearchEngine:
        """Return the configured search engine, creating a default lazily.

        Returns:
            The shared search engine instance for this runtime.
        """
        if self._search_engine is None:
            self._search_engine = AgentSearchEngine()
        return self._search_engine

    def get_chat_model(
        self, role: str = "research", request_timeout_s: float = LLM_REQUEST_TIMEOUT_S
    ) -> BaseChatModel:
        """Resolve the chat model for a role and request timeout.

        Resolution order is the context/local factory, explicit user-provided
        LLM configuration, environment-based OpenAI settings, then the model
        router.

        Args:
            role: Agent role used for routing and role-specific defaults.
            request_timeout_s: Per-request timeout in seconds.

        Returns:
            A configured chat model instance.
        """
        factory = current_model_factory_var.get() or self._global_model_factory
        if factory:
            return factory()

        from src.agents.model_router import resolve_chat_model_for_role

        llm_config = current_llm_config_var.get()
        if has_explicit_llm_config(llm_config, role):
            return resolve_chat_model_for_role(role, llm_config, timeout_s=request_timeout_s)

        base_url = os.environ.get("LLM_OPENAI_BASE_URL")
        api_key = os.environ.get("LLM_OPENAI_API_KEY")
        model = os.environ.get("LLM_DEFAULT_MODEL", "gemini-3.8-flash-high")
        if base_url and api_key:
            return ChatOpenAI(
                base_url=base_url,
                api_key=SecretStr(api_key),
                model=model,
                temperature=0.2,
                timeout=request_timeout_s,
                max_retries=0,
            )
        return resolve_chat_model_for_role(role, None, timeout_s=request_timeout_s)

    async def _close_orphaned_child(
        self,
        child_task: asyncio.Task | None,
        child_exec: AgentExecution,
        delegation: Delegation,
        parent: AgentExecution,
        run_id: str,
        reason: str,
    ) -> None:
        """Cancel and reconcile a child execution that outlived its parent.

        Closes the persisted child execution and delegation only when they are
        still pending or running; ledger failures are logged rather than raised
        so cleanup cannot mask the parent's original failure.

        Args:
            child_task: Running child task to cancel, if any.
            child_exec: Child execution record to mark cancelled.
            delegation: Delegation record to mark failed.
            parent: Parent execution that owns the delegation.
            run_id: Run identifier for ledger updates.
            reason: Cancellation reason stored on both records.
        """
        if child_task is not None and not child_task.done():
            child_task.cancel()
        if child_task is not None:
            with contextlib.suppress(BaseException):
                await child_task
        ledger = self.ledger
        try:
            persisted = await ledger.get_agent_execution(run_id, child_exec.id)
            if persisted is None or persisted.status in ("pending", "running"):
                child_exec.status = "cancelled"
                child_exec.error = reason
                child_exec.completed_at = datetime.now(timezone.utc)
                await ledger.save_agent_execution(child_exec)
                await ledger.append_event_transactional(
                    run_id=run_id,
                    event_type="agent.failed",
                    task_id=child_exec.task_id,
                    execution_id=child_exec.id,
                    payload={"execution_id": child_exec.id, "error": reason},
                )
            if delegation.status not in ("completed", "failed", "rejected"):
                delegation.status = "failed"
                delegation.error = reason
                await ledger.save_delegation(delegation)
                await ledger.append_event_transactional(
                    run_id=run_id,
                    event_type="delegation.failed",
                    task_id=parent.task_id,
                    execution_id=parent.id,
                    payload={"delegation_id": delegation.id, "error": reason},
                )
        except Exception as ce:
            logger.error(f"Could not close orphaned child {child_exec.id} of {parent.id}: {ce}")



agent_runtime = AutonomousAgentRuntime()
