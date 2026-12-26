"""Runtime message compaction and schema resolution helpers."""
import logging
from typing import Any

from pydantic import BaseModel

from src.agents.prompt_builder import (
    UNTRUSTED_INPUT_KEY_LABELS,  # noqa: F401
    contain_untrusted_model_inputs,  # noqa: F401
)

logger = logging.getLogger("mensetsu.agents.runtime")



AGENT_REVIEW_STAGES = {
    "planner": "plan",
    "company-research": "research",
    "technical-research": "research",
    "systems-deep-dive": "research",
    "job-analysis": "job",
    "evidence-evaluator": "synthesis",
    "curriculum": "curriculum",
    "lesson-writer": "curriculum",
    "session-writer": "curriculum",
    "interview-generation": "questions",
}


def _resolve_output_schema(agent_id: str, input_data: dict[str, Any] | None) -> type[BaseModel]:
    """Return the exact structured output schema class for an agent/stage/batch."""
    from src.agents.schemas import (
        AGENT_OUTPUT_SCHEMAS,
        CURRICULUM_STAGE_SCHEMAS,
        AgentTaskOutput,
        CategoryQuestionBatchOutput,
    )

    if agent_id == "interview-generation" and input_data and "target_category" in input_data:
        return CategoryQuestionBatchOutput
    if agent_id in {"curriculum", "lesson-writer"} and input_data and "curriculum_stage" in input_data:
        stage = input_data["curriculum_stage"]
        if stage in CURRICULUM_STAGE_SCHEMAS:
            return CURRICULUM_STAGE_SCHEMAS[stage]
    return AGENT_OUTPUT_SCHEMAS.get(agent_id, AgentTaskOutput)


def _mask_and_compact_messages(
    messages: list[Any],
    *,
    keep_recent_tools: int = 3,
    max_total_chars: int = 45000,
) -> list[Any]:
    """Apply observation masking and sliding-window compaction like coding agents."""
    from langchain_core.messages import HumanMessage, ToolMessage

    tool_indices = [i for i, m in enumerate(messages) if isinstance(m, ToolMessage)]
    keep_tool_set = set(tool_indices[-keep_recent_tools:]) if keep_recent_tools > 0 else set()

    masked: list[Any] = []
    for idx, msg in enumerate(messages):
        if isinstance(msg, ToolMessage) and idx not in keep_tool_set:
            raw = str(getattr(msg, "content", "") or "")
            if len(raw) > 400:
                tool_name = getattr(msg, "name", None) or "tool"
                masked.append(
                    ToolMessage(
                        content=f"[Archived tool output: {tool_name} ({len(raw)} chars), already processed]",
                        tool_call_id=msg.tool_call_id,
                        name=getattr(msg, "name", None),
                    )
                )
                continue
        masked.append(msg)

    clean = _sanitize_continuation_messages(masked)
    total_chars = sum(len(str(getattr(m, "content", "") or "")) for m in clean)
    if total_chars > max_total_chars and len(clean) > 6:
        head = clean[:1]
        tail = clean[-4:]
        while tail and isinstance(tail[0], ToolMessage):
            tail = tail[1:]
        middle_count = max(0, len(clean) - len(head) - len(tail))
        summary_msg = HumanMessage(
            content=(
                f"[Context compacted: {middle_count} earlier turn(s) archived to stay within token budget. "
                "Continue using your saved evidence IDs and findings.]"
            )
        )
        clean = _sanitize_continuation_messages([*head, summary_msg, *tail])
    return clean


def _sanitize_continuation_messages(messages: list[Any]) -> list[Any]:
    """Ensure every ToolMessage follows an AIMessage with valid, matching tool_calls."""
    from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

    sanitized: list[Any] = []
    idx = 0
    total = len(messages)
    while idx < total:
        msg = messages[idx]
        if isinstance(msg, SystemMessage):
            idx += 1
            continue
        if isinstance(msg, ToolMessage):
            idx += 1
            continue
        if isinstance(msg, AIMessage):
            valid_calls = getattr(msg, "tool_calls", None) or []
            invalid_calls = getattr(msg, "invalid_tool_calls", None) or []
            if valid_calls or invalid_calls:
                valid_ids = {
                    tc.get("id") for tc in valid_calls if isinstance(tc, dict) and tc.get("id")
                }
                invalid_ids = {
                    tc.get("id") for tc in invalid_calls if isinstance(tc, dict) and tc.get("id")
                }
                all_ids = valid_ids | invalid_ids
                matched_tools: list[Any] = []
                lookahead = idx + 1
                while lookahead < total and isinstance(messages[lookahead], ToolMessage):
                    t_msg = messages[lookahead]
                    if getattr(t_msg, "tool_call_id", None) in all_ids:
                        matched_tools.append(t_msg)
                    lookahead += 1
                matched_ids = {getattr(t, "tool_call_id", None) for t in matched_tools}
                # Never forward invalid_tool_calls (malformed JSON in function.arguments) to OpenAI/DeepSeek.
                if not invalid_calls and valid_ids and valid_ids.issubset(matched_ids):
                    sanitized.append(msg)
                    sanitized.extend(matched_tools)
                else:
                    text = (
                        msg.content
                        if isinstance(msg.content, str) and msg.content.strip()
                        else "[Attempted tool call with invalid or incomplete arguments]"
                    )
                    sanitized.append(AIMessage(content=text))
                    err_notes = [
                        str(getattr(t, "content", "") or "").strip()
                        for t in matched_tools
                        if str(getattr(t, "content", "") or "").strip()
                    ]
                    if err_notes:
                        sanitized.append(
                            HumanMessage(
                                content="Previous tool call failed validation; fix and retry:\n"
                                + "\n".join(err_notes)[:2000]
                            )
                        )
                idx = lookahead
                continue
        sanitized.append(msg)
        idx += 1
    return sanitized


