"""Evidence, finding, and execution note tools."""
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from langchain_core.tools import tool

from src.agents.runtime_support import (
    best_matching_excerpt,
)
from src.contracts.v1 import (
    AgentExecution,
    Artifact,
    EvidenceProvenance,
    ExecutionNote,
    SourceLink,
)

from .helpers import (
    SAVE_EVIDENCE_ALIASES,
    SAVE_FINDING_ALIASES,
    SAVE_FINDING_OPTIONAL,
    SaveEvidenceArgs,
    SaveFindingArgs,
    normalize_tool_args,
    parse_confidence,
)


def build_evidence_tools(
    runtime_obj: Any,
    execution: AgentExecution,
    run_id: str,
    helper_units: list[str],
    fetched_docs: dict[str, tuple[str, datetime, str]],
    tool_call_callback: Any = None,
) -> list[Any]:
    @tool(
        description=(
            "Save verified evidence from a page you already fetched with read_source. Arguments: "
            "source_url (the exact URL you passed to read_source; also: url, link, source), "
            "title (also: name, page_title), snippet (a verbatim substring copied from the fetched "
            "page text; also: quote, exact_quote, excerpt, citation, text), confidence (0.0-1.0)."
        ),
        args_schema=SaveEvidenceArgs,
    )
    async def save_evidence(**raw_args: Any) -> str:
        """Persist verified evidence only when it came from a fetched page.

        The snippet must be a verbatim substring of the document fetched via
        ``read_source`` during this execution; otherwise the closest passage
        is returned so the model can correct itself. On success the artifact
        is written to the ledger and registered as citable in this scope.

        Args:
            **raw_args: Source URL, title and snippet under their aliases,
                plus an optional confidence.

        Returns:
            The new evidence ID, or an ``Error:`` string when validation
            fails.
        """
        url_value = next(
            (raw_args[n] for n in SAVE_EVIDENCE_ALIASES["source_url"] if raw_args.get(n)), None
        )
        fetched = fetched_docs.get(str(url_value).strip().rstrip("/")) if url_value else None
        if fetched and not any(raw_args.get(n) for n in SAVE_EVIDENCE_ALIASES["title"]):
            raw_args = {**raw_args, "title": fetched[2]}
        args, arg_error = normalize_tool_args("save_evidence", raw_args, SAVE_EVIDENCE_ALIASES)
        if arg_error:
            return arg_error
        source_url, title, snippet = args["source_url"], args["title"], args["snippet"]
        confidence = parse_confidence(args["confidence"], "save_evidence")
        if isinstance(confidence, str):
            return confidence
        norm_url = source_url.strip().rstrip("/")
        if norm_url not in fetched_docs:
            return (
                f"Error: URL '{source_url}' was never fetched by 'read_source' in this execution. "
                f"You MUST call 'read_source' on the real URL before saving evidence from it."
            )

        doc_text, retrieved_at, _page_title = fetched_docs[norm_url]

        norm_doc = " ".join(doc_text.split()).lower()
        norm_snip = " ".join(snippet.split()).lower()
        if norm_snip not in norm_doc:
            excerpt = best_matching_excerpt(doc_text, snippet)
            return (
                f"Error: Snippet does not match text from '{source_url}'. "
                "The evidence snippet must be a verbatim excerpt of the fetched document. "
                f"Closest passage on that page (copy an exact substring from it): \"{excerpt}\""
            )

        art = Artifact(
            id=f"art_{uuid.uuid4().hex[:12]}",
            run_id=run_id,
            task_id=execution.task_id,
            agent_execution_id=execution.id,
            type="evidence",
            title=title,
            source_links=[SourceLink(title=title, url=source_url)],
            evidence=EvidenceProvenance(
                source_url=source_url,
                title=title,
                retrieved_at=retrieved_at,
                snippet=snippet,
                confidence=confidence,
            ),
            content={"snippet": snippet},
        )
        await runtime_obj.ledger.save_artifact(art)
        await runtime_obj.ledger.append_event_transactional(
            run_id=run_id,
            event_type="artifact.created",
            task_id=execution.task_id,
            execution_id=execution.id,
            payload={
                "artifact_id": art.id,
                "type": art.type,
                "title": art.title,
            },
        )
        await runtime_obj.ledger.append_event_transactional(
            run_id=run_id,
            event_type="evidence.saved",
            task_id=execution.task_id,
            execution_id=execution.id,
            payload={"source_id": art.id, "url": source_url, "title": title, "chunk_count": 1},
        )
        execution.artifact_ids.append(art.id)

        from src.agents.schemas import (
            current_execution_saved_evidence_ids_var,
            current_saved_evidence_ids_var,
        )

        valid_set = current_saved_evidence_ids_var.get()
        if valid_set is not None:
            valid_set.add(art.id)
        exec_saved_set = current_execution_saved_evidence_ids_var.get()
        if exec_saved_set is not None:
            exec_saved_set.add(art.id)
        return f"Evidence saved with ID: {art.id}"

    @tool(
        description=(
            "Save an atomic structured finding or research deduction. Arguments: category "
            "(also: topic, area), claim (also: finding, statement, text), confidence (0.0-1.0), "
            "evidence_ids (optional list of evidence IDs from save_evidence that support the claim)."
        ),
        args_schema=SaveFindingArgs,
    )
    async def save_finding(**raw_args: Any) -> str:
        """Record an atomic finding with references to existing evidence.

        Every supplied evidence ID must already exist in the run, preventing
        the model from inventing citations.

        Args:
            **raw_args: Category, claim and confidence under their aliases,
                plus an optional list of evidence IDs.

        Returns:
            The new finding ID and linked evidence IDs, or an ``Error:``
            string when validation fails.
        """
        args, arg_error = normalize_tool_args(
            "save_finding", raw_args, SAVE_FINDING_ALIASES, optional=SAVE_FINDING_OPTIONAL
        )
        if arg_error:
            return arg_error
        confidence = parse_confidence(args["confidence"], "save_finding")
        if isinstance(confidence, str):
            return confidence
        category, claim = args["category"], args["claim"]
        raw_ids = args.get("evidence_ids") or []
        if isinstance(raw_ids, str):
            raw_ids = [raw_ids]
        if not isinstance(raw_ids, list) or not all(isinstance(i, str) for i in raw_ids):
            return "Error: save_finding 'evidence_ids' must be a list of evidence ID strings."
        from src.agents.schemas import current_saved_evidence_ids_var

        known_ids = set(current_saved_evidence_ids_var.get() or [])
        known_ids.update(
            a.id for a in await runtime_obj.ledger.list_artifacts_for_run(run_id) if a.type == "evidence"
        )
        unknown_ids = sorted({i for i in raw_ids if i not in known_ids})
        if unknown_ids:
            return (
                f"Error: save_finding evidence_ids {unknown_ids} do not exist in this run. "
                "Cite only IDs returned by save_evidence or listed in your task context."
            )
        evidence_ids = list(dict.fromkeys(raw_ids))

        start_t = time.perf_counter()
        finding_id = f"find_{uuid.uuid4().hex[:12]}"
        await runtime_obj.ledger.append_event_transactional(
            run_id=run_id,
            event_type="finding.saved",
            task_id=execution.task_id,
            execution_id=execution.id,
            payload={
                "finding_id": finding_id,
                "category": category,
                "claim": claim,
                "confidence": confidence,
                "evidence_ids": evidence_ids,
            },
        )
        dur = (time.perf_counter() - start_t) * 1000
        if tool_call_callback:
            await tool_call_callback(
                "save_finding",
                "completed",
                {"category": category, "claim": claim, "evidence_ids": evidence_ids},
                "Finding saved",
                dur,
            )
        linked = f" linked to {', '.join(evidence_ids)}" if evidence_ids else ""
        return f"Finding saved: {finding_id}{linked}"

    @tool(description="Append a public progress note or decision milestone.")
    async def update_notes(note_text: str) -> str:
        """Append a public progress note to the execution and its event log.

        Args:
            note_text: Human-readable milestone or decision text.

        Returns:
            A short confirmation string.
        """
        note = ExecutionNote(ts=datetime.now(timezone.utc), text=note_text)
        execution.notes.append(note)
        await runtime_obj.ledger.append_event_transactional(
            run_id=run_id,
            event_type="agent.activity",
            task_id=execution.task_id,
            execution_id=execution.id,
            payload={
                "execution_id": execution.id,
                "activity_type": "note_update",
                "description": note_text,
            },
        )
        return "Note recorded."

    return [save_evidence, save_finding, update_notes]
