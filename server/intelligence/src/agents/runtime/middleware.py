"""Middleware stack builder for autonomous agent loop executions."""
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ToolCallLimitMiddleware,
    wrap_model_call,
    wrap_tool_call,
)
from langchain.agents.structured_output import ToolStrategy
from langchain_core.language_models.chat_models import BaseChatModel

from src.agents.prompt_builder import (
    UNTRUSTED_INPUT_KEY_LABELS,  # noqa: F401
    contain_untrusted_model_inputs,  # noqa: F401
    extract_cached_tokens,
)
from src.agents.runtime_support import (
    EVIDENCE_FLOOR_BY_AGENT,
    FINALIZE_MIN_WALL_TIME_RESERVE_S,
    FINALIZE_MODEL_CALL_HEADROOM,
    FINALIZE_RESERVED_MODEL_CALLS,
    FINALIZE_RESERVED_TOOL_CALLS,
    FINALIZE_TIME_RATIO,
    MAX_MISSING_OUTPUT_TOOL_NUDGES,
    ExecutionBudgetClock,
    build_llm_retry_middleware,
    build_provider_slot_middleware,
    build_tool_choice_fallback_middleware,
    current_lost_lease_var,
    token_budget_exhausted,
)
from src.contracts.v1 import (
    AgentExecution,
    ToolInvocation,
)
from src.orchestration.id_validator import validate_id
from src.orchestration.limits import provider_key
from src.orchestration.sanitizer import sanitize_data

from .helpers import _mask_and_compact_messages, _resolve_output_schema

logger = logging.getLogger("mensetsu.agents.runtime")

def build_loop_middleware(
    *,
    runtime_obj: Any,
    self_ledger: Any,
    exec_rec: AgentExecution,
    agent_id: str,
    defn: Any,
    run_id: str,
    task_id: str,
    depth: int,
    current_ancestors: list[str],
    model_override: BaseChatModel | None,
    input_data: dict[str, Any] | None,
    chat_model: BaseChatModel,
    provider_name: str,
    model_name: str,
    budget_clock: ExecutionBudgetClock,
) -> tuple[list[Any], list[Any], Any]:
    class ActivityMiddleware(AgentMiddleware):
        async def abefore_model(self, state: Any, runtime: Any = None) -> Any:
            """Emit an activity event before each model dispatch.

            Args:
                state: Agent state containing the message list.
                runtime: Optional LangChain runtime object.

            Returns:
                Always ``None`` so the graph proceeds unchanged.
            """
            _msgs = state.get("messages", []) if isinstance(state, dict) else []
            step_num = exec_rec.budgets_used.model_calls + 1
            await self_ledger.append_event_transactional(
                run_id=run_id,
                event_type="agent.activity",
                task_id=task_id,
                execution_id=exec_rec.id,
                payload={
                    "execution_id": exec_rec.id,
                    "activity_type": "model_step_started",
                    "description": f"Step {step_num}: Dispatched prompt to {exec_rec.model_name} (in-flight)",
                },
            )
            return None

        async def aafter_model(self, state: Any, runtime: Any = None) -> Any:
            """Count the model call and record usage/activity events.

            Inspects the last message for tool calls or reasoning, and adds
            token usage to the execution budget when present.

            Args:
                state: Agent state containing the message list.
                runtime: Optional LangChain runtime object.

            Returns:
                Always ``None`` so the graph proceeds unchanged.
            """
            exec_rec.budgets_used.model_calls += 1
            msgs = state.get("messages", []) if isinstance(state, dict) else []
            if msgs:
                last_m = msgs[-1]
                tc_list = getattr(last_m, "tool_calls", []) or []
                step_desc = ""
                if tc_list:
                    intents = [f"call {t.get('name')}" for t in tc_list]
                    step_desc = f"Action: {', '.join(intents)}"
                elif getattr(last_m, "content", None):
                    txt = str(last_m.content).strip()
                    if txt and not txt.startswith("{"):
                        step_desc = f"Reasoning: {txt[:160]}"
                    else:
                        step_desc = f"Generated structured output deliverable ({len(txt)} chars)"
                if step_desc:
                    await self_ledger.append_event_transactional(
                        run_id=run_id,
                        event_type="agent.activity",
                        task_id=task_id,
                        execution_id=exec_rec.id,
                        payload={
                            "execution_id": exec_rec.id,
                            "activity_type": "model_step",
                            "description": step_desc,
                        },
                    )
                usage = getattr(last_m, "usage_metadata", None)
                if isinstance(usage, dict):
                    tokens_in = usage.get("input_tokens")
                    tokens_out = usage.get("output_tokens")
                    if (
                        "input_tokens" in usage
                        and "output_tokens" in usage
                        and isinstance(tokens_in, int)
                        and not isinstance(tokens_in, bool)
                        and tokens_in >= 0
                        and isinstance(tokens_out, int)
                        and not isinstance(tokens_out, bool)
                        and tokens_out >= 0
                    ):
                        exec_rec.budgets_used.tokens_in += tokens_in
                        exec_rec.budgets_used.tokens_out += tokens_out
                        cached_tokens = extract_cached_tokens(last_m)
                        await self_ledger.append_event_transactional(
                            run_id=run_id,
                            event_type="agent.model_usage",
                            task_id=task_id,
                            execution_id=exec_rec.id,
                            payload={
                                "agent_id": agent_id,
                                "model_provider": provider_name,
                                "model_name": model_name,
                                "input_tokens": tokens_in,
                                "output_tokens": tokens_out,
                                "cached_tokens": cached_tokens,
                                "total_tokens": tokens_in + tokens_out,
                            },
                        )
            return None

    @wrap_tool_call
    async def intercept_tool_call(request, handler):
        """Authorize, record and execute one tool invocation.

        Rejects tools outside the agent's allowlist, aborts cooperatively on
        lease loss, and persists started/completed/failed invocations with
        sanitized inputs and bounded output summaries.

        Args:
            request: Tool call request containing name and arguments.
            handler: Downstream tool executor.

        Returns:
            The tool result, or a ``ToolMessage`` error for disallowed tools.

        Raises:
            RuntimeError: If the run's lease has been lost.
            Exception: Any tool execution error, after recording failure.
        """
        lost_ev = current_lost_lease_var.get()
        if lost_ev and lost_ev.is_set():
            raise RuntimeError("Lease lost: cooperative abort at tool boundary.")
        tc = getattr(request, "tool_call", {}) or {}
        t_name = tc.get("name", "tool") if isinstance(tc, dict) else getattr(tc, "name", "tool")
        t_args = tc.get("args", {}) if isinstance(tc, dict) else getattr(tc, "args", {})

        if t_name not in defn.allowed_tools:
            st = time.perf_counter()
            t_id = f"tool_{uuid.uuid4().hex[:12]}"
            inv = ToolInvocation(
                id=t_id,
                execution_id=validate_id(exec_rec.id, "execution_id"),
                tool_name=t_name,
                status="failed",
                duration_ms=0.0,
                sanitized_input=sanitize_data(t_args),
                output_summary="",
                error=f"Tool '{t_name}' is not allowed for agent '{agent_id}'.",
                started_at=datetime.now(timezone.utc),
            )
            await self_ledger.save_tool_invocation(inv, run_id=run_id)
            await self_ledger.append_event_transactional(
                run_id=run_id,
                event_type="tool.failed",
                task_id=task_id,
                execution_id=exec_rec.id,
                tool_invocation_id=inv.id,
                payload={"tool_invocation_id": inv.id, "tool_name": t_name, "error": inv.error},
            )
            from langchain_core.messages import ToolMessage
            tc_id = tc.get("id", t_id) if isinstance(tc, dict) else getattr(tc, "id", t_id)
            return ToolMessage(
                content=f"Error: Tool '{t_name}' is not allowed for agent '{agent_id}'. Allowed tools: {sorted(defn.allowed_tools)}.",
                tool_call_id=tc_id,
                status="error",
            )

        st = time.perf_counter()
        t_id = f"tool_{uuid.uuid4().hex[:12]}"
        inv = ToolInvocation(
            id=t_id,
            execution_id=validate_id(exec_rec.id, "execution_id"),
            tool_name=t_name,
            status="running",
            duration_ms=0.0,
            sanitized_input=sanitize_data(t_args),
            output_summary="",
            started_at=datetime.now(timezone.utc),
        )
        await self_ledger.save_tool_invocation(inv, run_id=run_id)
        await self_ledger.append_event_transactional(
            run_id=run_id,
            event_type="tool.started",
            task_id=task_id,
            execution_id=exec_rec.id,
            tool_invocation_id=inv.id,
            payload={
                "tool_invocation_id": inv.id,
                "tool_name": t_name,
                "sanitized_input": inv.sanitized_input,
            },
        )

        exec_rec.tool_call_count += 1
        exec_rec.budgets_used.tool_calls += 1
        try:
            out = await handler(request)
            dur = (time.perf_counter() - st) * 1000
            out_content = getattr(out, "content", str(out))
            inv.status = "completed"
            inv.duration_ms = dur
            inv.output_summary = str(out_content)[:300]
            await self_ledger.save_tool_invocation(inv, run_id=run_id)
            await self_ledger.append_event_transactional(
                run_id=run_id,
                event_type="tool.completed",
                task_id=task_id,
                execution_id=exec_rec.id,
                tool_invocation_id=inv.id,
                payload={
                    "tool_invocation_id": inv.id,
                    "tool_name": t_name,
                    "duration_ms": dur,
                    "summary": inv.output_summary,
                },
            )
            return out
        except Exception as te:
            dur = (time.perf_counter() - st) * 1000
            inv.status = "failed"
            inv.duration_ms = dur
            inv.error = str(te)
            await self_ledger.save_tool_invocation(inv, run_id=run_id)
            await self_ledger.append_event_transactional(
                run_id=run_id,
                event_type="tool.failed",
                task_id=task_id,
                execution_id=exec_rec.id,
                tool_invocation_id=inv.id,
                payload={"tool_invocation_id": inv.id, "tool_name": t_name, "error": str(te)},
            )
            raise te

    tools = runtime_obj.create_tools_for_execution(
        execution=exec_rec,
        run_id=run_id,
        depth=depth,
        ancestors=current_ancestors,
        tool_call_callback=None,
        model_override=model_override,
    )

    schema_cls = _resolve_output_schema(agent_id, input_data)
    tool_strategy = ToolStrategy(schema_cls, handle_errors=True)
    from langchain_core.messages import AIMessage, HumanMessage

    response_tool_name = schema_cls.__name__

    evidence_floor = EVIDENCE_FLOOR_BY_AGENT.get(agent_id, 0)
    save_tools = {"read_source", "save_evidence"}

    def own_saved_ids() -> list[str]:
        """Return sorted evidence IDs saved by this execution.

        Returns:
            The execution-local saved evidence IDs, or an empty list.
        """
        from src.agents.schemas import current_execution_saved_evidence_ids_var

        return sorted(current_execution_saved_evidence_ids_var.get() or [])

    async def emit_budget_activity(description: str) -> None:
        """Log and persist a budget-control activity event.

        Args:
            description: Human-readable explanation of the budget transition.
        """
        logger.info(f"Execution {exec_rec.id} ({agent_id}): {description}")
        await self_ledger.append_event_transactional(
            run_id=run_id,
            event_type="agent.activity",
            task_id=task_id,
            execution_id=exec_rec.id,
            payload={
                "execution_id": exec_rec.id,
                "activity_type": "budget_control",
                "description": description,
            },
        )

    budget_mode = {"value": "normal"}

    @wrap_model_call
    async def budget_finalizer_middleware(request, handler):
        """Steer the model toward finalization as budgets run low.

        When tool, model, token, or time budgets approach their reserves it
        disables research tools and injects a system directive to emit the
        structured output; in the reserve phase it leaves only read/save
        tools enabled so evidence requirements can still be met.

        Args:
            request: Model call request with messages and tools.
            handler: Next middleware/handler in the chain.

        Returns:
            The model response from the possibly-overridden request.
        """
        used_tools = exec_rec.budgets_used.tool_calls
        used_models = exec_rec.budgets_used.model_calls
        rem_tools = exec_rec.budgets.tool_calls - used_tools
        rem_models = exec_rec.budgets.model_calls - used_models
        active_s = budget_clock.active_elapsed_s()
        rem_time_ratio = 1.0 - (active_s / max(1.0, budget_clock.budget_s))
        saved_ids = own_saved_ids()

        rem_time_s = budget_clock.remaining_s()
        if (
            rem_tools <= FINALIZE_RESERVED_TOOL_CALLS
            or rem_models <= FINALIZE_RESERVED_MODEL_CALLS
            or token_budget_exhausted(exec_rec.budgets, exec_rec.budgets_used)
            or rem_time_ratio <= FINALIZE_TIME_RATIO
            or rem_time_s <= FINALIZE_MIN_WALL_TIME_RESERVE_S
        ):
            if budget_mode["value"] != "finalize":
                budget_mode["value"] = "finalize"
                from src.agents.schemas import budget_finalizing_var

                budget_finalizing_var.set(True)
                used_tokens = (
                    exec_rec.budgets_used.tokens_in + exec_rec.budgets_used.tokens_out
                )
                await emit_budget_activity(
                    f"Research budget exhausted: forcing final output with "
                    f"{len(saved_ids)} saved evidence item(s) and {used_tokens} token(s) used"
                )
            saved_list = ", ".join(saved_ids) if saved_ids else "none"
            warn_msg = HumanMessage(
                content=(
                    "CRITICAL: Research budget is nearly exhausted. "
                    "Stop calling research tools. You must call the final output tool now "
                    f"('{response_tool_name}') with your accumulated evidence and findings. "
                    f"You saved {len(saved_ids)} evidence item(s) in this execution: {saved_list}. "
                    "Cite only these exact IDs (or IDs from the task context); do not invent IDs."
                )
            )
            msgs = list(request.messages) + [warn_msg]
            req = request.override(messages=msgs, tools=[], tool_choice="required")
            return await handler(req)

        missing = max(0, evidence_floor - len(saved_ids))
        if request.tools and missing and rem_tools <= missing * 2 + 2:
            if budget_mode["value"] != "reserve":
                budget_mode["value"] = "reserve"
                await emit_budget_activity(
                    f"Research budget low: restricting to read/save tools; {missing} more evidence needed"
                )
            reserve_msg = HumanMessage(
                content=(
                    f"Budget reserve: you still need {missing} more saved evidence item(s) and have "
                    f"{rem_tools} tool call(s) left. web_search is disabled. Use read_source on a URL "
                    "you already found, then save_evidence with an exact quote from it."
                )
            )
            kept = [t for t in request.tools if getattr(t, "name", None) in save_tools]
            req = request.override(messages=list(request.messages) + [reserve_msg], tools=kept)
            return await handler(req)
        if not request.tools and not any(
            getattr(m, "tool_call_id", None) for m in request.messages
        ):
            return await handler(request.override(tool_choice="required"))
        return await handler(request)

    llm_retry_middleware = build_llm_retry_middleware(f"Execution {exec_rec.id} ({agent_id})")

    missing_output_nudges = {"count": 0}

    @wrap_model_call
    async def require_output_tool_middleware(request, handler):
        """Re-prompt when the model replies without calling the output tool.

        Nudges are capped at ``MAX_MISSING_OUTPUT_TOOL_NUDGES`` so a
        non-compliant model cannot loop indefinitely.

        Args:
            request: Model call request.
            handler: Next middleware/handler in the chain.

        Returns:
            The first response that includes a tool call, or the final
            response once nudges are exhausted.
        """
        response = await handler(request)
        while missing_output_nudges["count"] < MAX_MISSING_OUTPUT_TOOL_NUDGES:
            ai_msg = next(
                (m for m in reversed(getattr(response, "result", []) or []) if isinstance(m, AIMessage)),
                None,
            )
            if ai_msg is None or ai_msg.tool_calls or getattr(ai_msg, "invalid_tool_calls", None):
                return response
            missing_output_nudges["count"] += 1
            logger.warning(
                f"Execution {exec_rec.id} ({agent_id}): model returned no tool call "
                f"(content {len(str(ai_msg.content or ''))} chars); re-prompting for {response_tool_name} "
                f"({missing_output_nudges['count']}/{MAX_MISSING_OUTPUT_TOOL_NUDGES})"
            )
            await self_ledger.append_event_transactional(
                run_id=run_id,
                event_type="agent.activity",
                task_id=task_id,
                execution_id=exec_rec.id,
                payload={
                    "execution_id": exec_rec.id,
                    "activity_type": "output_reprompt",
                    "description": f"No tool call returned; re-prompting for {response_tool_name}",
                },
            )
            nudge = HumanMessage(
                content=(
                    f"Your last reply contained no tool call. You must call {response_tool_name} "
                    "now with your complete structured output. Do not reply with plain text."
                )
            )
            response = await handler(
                request.override(messages=list(request.messages) + [ai_msg, nudge])
            )
        return response

    @wrap_model_call
    async def message_hygiene_middleware(request, handler):
        """Mask old tool outputs, compact oversized histories, and enforce tool_call pairing."""
        cleaned = _mask_and_compact_messages(list(request.messages))
        return await handler(request.override(messages=cleaned))

    middleware = [
        ModelCallLimitMiddleware(
            run_limit=exec_rec.budgets.model_calls + FINALIZE_MODEL_CALL_HEADROOM
        ),
        ToolCallLimitMiddleware(
            run_limit=max(1, exec_rec.budgets.tool_calls - FINALIZE_RESERVED_TOOL_CALLS)
        ),
        ActivityMiddleware(),
        intercept_tool_call,
        budget_finalizer_middleware,
        require_output_tool_middleware,
        message_hygiene_middleware,
        llm_retry_middleware,
        build_tool_choice_fallback_middleware(chat_model),
        build_provider_slot_middleware(provider_key(chat_model)),
    ]
    return middleware, tools, tool_strategy
