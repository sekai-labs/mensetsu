"""LangGraph assembly for the deterministic static workflow."""
import asyncio
from collections.abc import Hashable
from typing import Any

from langgraph.graph import END, START, StateGraph

from src.db.client import SurrealDirectClient
from src.orchestration.ledger import SurrealLedgerRepository
from src.orchestration.static_curriculum import build_curriculum_nodes
from src.orchestration.static_input import build_input_nodes
from src.orchestration.static_outputs import build_final_review_node, build_output_nodes
from src.orchestration.static_questions import build_question_nodes
from src.orchestration.static_research import build_research_nodes
from src.orchestration.static_support import StaticWorkflowState, build_support, merge_dict
from src.orchestration.static_synthesis import build_synthesis_nodes

__all__ = ["StaticWorkflowState", "build_static_workflow"]


def build_static_workflow(
    checkpointer: Any,
    ledger: SurrealLedgerRepository | None = None,
    db_client: SurrealDirectClient | None = None,
    mode: str = "full",
):
    """Assemble and compile the static interview-preparation workflow graph.

    Args:
        checkpointer: LangGraph checkpointer; optional only in
            ``"normalize_only"`` mode, where an in-memory saver is used.
        ledger: Optional ledger repository; built from ``db_client`` if omitted.
        db_client: Optional SurrealDB client when no ledger is provided.
        mode: One of ``"full"``, ``"normalize_only"``, or ``"outputs_only"``.

    Returns:
        The compiled LangGraph application.

    Raises:
        ValueError: For an unknown mode, or when a checkpointer is missing in a
            mode that requires durable execution.
    """
    if mode not in ("full", "normalize_only", "outputs_only"):
        raise ValueError(f"Unknown static workflow mode '{mode}'.")
    if checkpointer is None:
        if mode == "normalize_only":
            from langgraph.checkpoint.memory import InMemorySaver

            checkpointer = InMemorySaver()
        else:
            raise ValueError("Checkpointer is required to compile static workflow.")
    ledger = ledger or SurrealLedgerRepository(db_client=db_client)
    from src.agents.runtime import current_ledger_var

    current_ledger_var.set(ledger)
    db = db_client or ledger.db

    support = build_support(ledger, db)
    normalize_input_node = build_input_nodes(support)
    company_research_node, job_analysis_node, technical_research_node = build_research_nodes(
        support
    )
    synthesize_node = build_synthesis_nodes(support)
    curriculum_node = build_curriculum_nodes(support)
    generate_questions_node, validate_questions_node, validate_condition = build_question_nodes(
        support
    )
    final_review_node = build_final_review_node(support, mode=mode)
    persist_outputs_node = build_output_nodes(support, generate_questions_node)

    if mode == "normalize_only":
        normalize_builder = StateGraph(StaticWorkflowState)
        normalize_builder.add_node("normalize", normalize_input_node)
        normalize_builder.add_edge(START, "normalize")
        normalize_builder.add_edge("normalize", END)
        return normalize_builder.compile(checkpointer=checkpointer)

    async def revision_requested_node(state: StaticWorkflowState) -> dict[str, Any]:
        """Terminal no-op node signalling a revision returned to the caller.

        Args:
            state: Static workflow state; unused.

        Returns:
            An empty state update.
        """
        return {}

    async def revise_research_node(state: StaticWorkflowState) -> dict[str, Any]:
        """Rerun company and technical research concurrently for a revision.

        Args:
            state: Static workflow state requesting a research revision.

        Returns:
            Merged research results and missing-research reasons.

        Raises:
            RuntimeError: When either rerun reports missing research.
        """
        support.check_lease()
        results = await asyncio.gather(
            company_research_node(state),
            technical_research_node(state),
        )
        research: dict[str, Any] = {}
        missing: dict[str, str] = {}
        for result in results:
            research = merge_dict(research, result.get("research_results") or {})
            missing = merge_dict(missing, result.get("missing_research") or {})
        if missing:
            details = "; ".join(f"{area}: {reason}" for area, reason in sorted(missing.items()))
            raise RuntimeError(f"Final revision research rerun failed for {state.run_id}: {details}")
        return {"research_results": research, "missing_research": missing}

    def route_final_review(state: StaticWorkflowState) -> str:
        """Route from final review to persistence, a revision stage, or the outer graph.

        Args:
            state: Static workflow state with revision routing fields.

        Returns:
            The next graph node name.
        """
        if state.revision_returned_to_outer:
            return "revision_requested"
        target = state.revision_target
        if not target:
            return "persist_outputs"
        return {
            "research": "revise_research",
            "job": "job_analysis",
            "synthesis": "synthesize",
            "curriculum": "curriculum",
            "questions": "generate_questions",
        }[target]

    builder = StateGraph(StaticWorkflowState)
    builder.add_node("synthesize", synthesize_node)
    builder.add_node("curriculum", curriculum_node)
    builder.add_node("generate_questions", generate_questions_node)
    builder.add_node("validate_questions", validate_questions_node)
    builder.add_node("final_review", final_review_node)
    builder.add_node("revision_requested", revision_requested_node)
    builder.add_node("persist_outputs", persist_outputs_node)
    builder.add_node("revise_research", revise_research_node)

    if mode == "outputs_only":
        builder.add_edge(START, "synthesize")
    else:
        builder.add_node("normalize", normalize_input_node)
        builder.add_node("company_research", company_research_node)
        builder.add_node("job_analysis", job_analysis_node)
        builder.add_node("technical_research", technical_research_node)
        builder.add_edge(START, "normalize")
        builder.add_edge("normalize", "company_research")
        builder.add_edge("normalize", "job_analysis")
        builder.add_edge("normalize", "technical_research")
        builder.add_edge("company_research", "synthesize")
        builder.add_edge("job_analysis", "synthesize")
        builder.add_edge("technical_research", "synthesize")
        builder.add_edge("revise_research", "synthesize")

    builder.add_edge("synthesize", "curriculum")
    builder.add_edge("curriculum", "generate_questions")
    builder.add_edge("generate_questions", "validate_questions")
    builder.add_conditional_edges(
        "validate_questions",
        validate_condition,
        {"generate_questions": "generate_questions", "final_review": "final_review"},
    )
    final_review_paths: dict[Hashable, str] = {
        "revision_requested": "revision_requested",
        "persist_outputs": "persist_outputs",
        "synthesize": "synthesize",
        "curriculum": "curriculum",
        "generate_questions": "generate_questions",
    }
    if mode == "full":
        final_review_paths.update(
            {"revise_research": "revise_research", "job_analysis": "job_analysis"}
        )
    builder.add_conditional_edges("final_review", route_final_review, final_review_paths)
    builder.add_edge("revision_requested", END)
    builder.add_edge("persist_outputs", END)

    return builder.compile(checkpointer=checkpointer)
