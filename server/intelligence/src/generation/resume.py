import asyncio

from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langgraph.errors import GraphRecursionError
from pydantic import BaseModel, Field, model_validator

from src.agents.runtime import (
    LLM_REQUEST_TIMEOUT_S,
    agent_runtime,
    build_llm_retry_middleware,
    build_provider_slot_middleware,
    build_tool_choice_fallback_middleware,
)
from src.db.client import SurrealDirectClient
from src.extractor.models import PromptInjectionDefense
from src.generation.persistence import persist_record
from src.orchestration.limits import provider_key

db_client = SurrealDirectClient()

RESUME_EXTRACTION_RECURSION_LIMIT = 8


class ResumeExtractionError(RuntimeError):
    pass


class ResumeEvidence(BaseModel):
    skill_or_topic: str
    quote: str = Field(description="Verbatim excerpt copied from the candidate resume text")
    context: str = Field(description="Context of the experience or project")
    confidence: float = Field(ge=0.0, le=1.0, default=0.9)


class ExtractedResumeSkill(BaseModel):
    name: str
    category: str = Field(default="General", description="e.g. Systems, Frontend, Cloud, Tooling")
    evidence: list[ResumeEvidence] = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0, default=0.9)


class DynamicResumeExtraction(BaseModel):
    candidate_name: str | None = Field(
        default=None,
        description="Candidate name exactly as written; null if the resume does not state it",
    )
    summary: str | None = Field(
        default=None,
        description="Short factual summary of the resume; null if it cannot be derived",
    )
    skills: list[ExtractedResumeSkill] = Field(default_factory=list)
    experience_highlights: list[str] = Field(default_factory=list)


def normalize_whitespace(text: str) -> str:
    """Collapse all runs of whitespace to single spaces.

    Used to compare evidence quotes against the resume regardless of line
    wrapping or spacing differences.

    Args:
        text: Input text, possibly multiline.

    Returns:
        The text with whitespace runs replaced by one space and no leading or
        trailing space.
    """
    return " ".join(text.split())


def grounded_resume_schema(resume_text: str) -> type[DynamicResumeExtraction]:
    """Build a resume schema that rejects non-verbatim evidence quotes.

    The returned model subclass embeds the supplied resume text in a
    post-validation check, enforcing that every evidence quote appears in the
    resume after whitespace normalization.

    Args:
        resume_text: The candidate resume the model must ground its quotes in.

    Returns:
        A ``DynamicResumeExtraction`` subclass with the grounding validator
        attached.
    """
    flat_resume = normalize_whitespace(resume_text)

    class _ValidatedResumeExtraction(DynamicResumeExtraction):
        @model_validator(mode="after")
        def quotes_are_verbatim(self) -> "_ValidatedResumeExtraction":
            """Validate that every evidence quote occurs in the resume text."""
            missing = [
                f"{skill.name}: {ev.quote!r}"
                for skill in self.skills
                for ev in skill.evidence
                if not normalize_whitespace(ev.quote)
                or normalize_whitespace(ev.quote) not in flat_resume
            ]
            if missing:
                raise ValueError(
                    "Every evidence quote must be copied verbatim from the resume text. "
                    f"These quotes do not appear in the resume: {'; '.join(missing[:10])}"
                )
            return self

    # ToolStrategy derives the synthetic output tool name from the class name.
    # Keep the wire name stable across the validated subclass.
    _ValidatedResumeExtraction.__name__ = DynamicResumeExtraction.__name__
    _ValidatedResumeExtraction.__qualname__ = DynamicResumeExtraction.__qualname__
    return _ValidatedResumeExtraction


async def extract_resume(final_text: str, workspace_id: str) -> DynamicResumeExtraction:
    """Extract grounded, structured skills from resume text via an LLM agent.

    The resume is wrapped as untrusted input to mitigate prompt injection.
    The agent must cite verbatim evidence, and its output is validated against
    :func:`grounded_resume_schema`. The call is bounded by twice the standard
    LLM request timeout and a recursion limit.

    Args:
        final_text: Trimmed resume text to analyze.
        workspace_id: Workspace identifier used for logging/retry context.

    Returns:
        The validated extraction model.

    Raises:
        ResumeExtractionError: If the graph exceeds its recursion limit, the
            call times out, or no structured response is produced.
    """
    contained_text = PromptInjectionDefense.wrap_untrusted_input(
        final_text, label="CANDIDATE_RESUME"
    )
    system_prompt = (
        "You are an expert technical interviewer and resume analyst. Extract technical skills, tools, "
        "frameworks, and architecture competencies from the provided candidate resume. Do NOT invent skills. "
        "Every skill MUST cite at least one evidence quote copied verbatim from the resume text. "
        "Set candidate_name and summary to null when the resume does not support them."
    )
    chat_model = agent_runtime.get_chat_model()
    agent = create_agent(
        model=chat_model,
        tools=[],
        system_prompt=system_prompt,
        response_format=ToolStrategy(grounded_resume_schema(final_text), handle_errors=True),
        middleware=[
            build_llm_retry_middleware(f"Resume extraction ({workspace_id})"),
            build_tool_choice_fallback_middleware(chat_model),
            build_provider_slot_middleware(provider_key(chat_model)),
        ],
        checkpointer=False,
    )
    try:
        async with asyncio.timeout(LLM_REQUEST_TIMEOUT_S * 2):
            res = await agent.ainvoke(
                {"messages": [{"role": "user", "content": f"Resume:\n\n{contained_text}"}]},
                config={"recursion_limit": RESUME_EXTRACTION_RECURSION_LIMIT},
            )
    except GraphRecursionError as e:
        raise ResumeExtractionError(
            f"Resume extraction for workspace {workspace_id} produced no valid structured output "
            f"within {RESUME_EXTRACTION_RECURSION_LIMIT} graph steps."
        ) from e
    except TimeoutError as e:
        raise ResumeExtractionError(
            f"Resume extraction for workspace {workspace_id} timed out after {LLM_REQUEST_TIMEOUT_S * 2:.0f}s."
        ) from e
    structured = res.get("structured_response") if isinstance(res, dict) else None
    if not isinstance(structured, DynamicResumeExtraction):
        raise ResumeExtractionError(
            f"Resume extraction for workspace {workspace_id} returned no structured response."
        )
    return structured


async def parse_resume_activity(
    workspace_id: str,
    resume_text: str,
    db_client: SurrealDirectClient | None = None,
) -> dict:
    """Parse resume text, persist the extraction, and return its summary.

    Rejects empty input, invokes :func:`extract_resume`, flattens the first
    evidence quote per skill for the summary field, and upserts the record
    keyed by ``res_<workspace_id>``.

    Args:
        workspace_id: Workspace identifier; also forms the resume record ID.
        resume_text: Raw resume text to parse.
        db_client: Optional database client; falls back to the module-level
            client when omitted.

    Returns:
        A dict with extracted skills, candidate name, summary, experience
        highlights, and the trimmed raw text.

    Raises:
        ValueError: If the resume text is empty after trimming.
        ResumeExtractionError: If extraction fails; see :func:`extract_resume`.
    """
    final_text = resume_text.strip()
    if not final_text:
        raise ValueError(f"No resume text available to parse for workspace {workspace_id}.")
    extraction = await extract_resume(final_text, workspace_id)
    extracted_skills_list = [
        {
            "name": s.name,
            "category": s.category,
            "evidence_snippet": s.evidence[0].quote,
            "confidence": s.confidence,
            "evidence": [e.model_dump() for e in s.evidence],
        }
        for s in extraction.skills
    ]
    skills_names = [s["name"] for s in extracted_skills_list]
    client_to_use = db_client or globals()["db_client"]
    await persist_record(
        db_client=client_to_use,
        table="resume",
        record_id=f"res_{workspace_id}",
        fields={
            "workspace_id": workspace_id,
            "candidate_name": extraction.candidate_name,
            "summary": extraction.summary,
            "raw_text": final_text,
            "parsed_skills": skills_names,
            "extracted_skills": extracted_skills_list,
            "experience": [],
            "education": [],
            "experience_highlights": extraction.experience_highlights,
        },
    )
    return {
        "extracted_skills": extracted_skills_list,
        "candidate_name": extraction.candidate_name,
        "summary": extraction.summary,
        "experience_highlights": extraction.experience_highlights,
        "raw_text": final_text,
    }


async def load_parsed_resume(
    workspace_id: str, db_client: SurrealDirectClient | None = None
) -> dict | None:
    """Load a previously parsed resume record for a workspace.

    Args:
        workspace_id: Workspace identifier; the record ID is
            ``res_<workspace_id>``.
        db_client: Optional database client; falls back to the module-level
            client when omitted.

    Returns:
        The stored extraction fields (skills, candidate name, summary,
        highlights, raw text), or ``None`` when no record with raw text
        exists.
    """
    client_to_use = db_client or globals()["db_client"]
    res = await client_to_use.execute_query(
        "SELECT * FROM type::record('resume', $rid);", vars={"rid": f"res_{workspace_id}"}
    )
    rows = [
        r
        for item in res
        if isinstance(item, dict)
        for r in (item.get("result") or [])
        if isinstance(r, dict)
    ]
    if not rows or not rows[-1].get("raw_text"):
        return None
    row = rows[-1]
    return {
        "extracted_skills": row.get("extracted_skills") or [],
        "candidate_name": row.get("candidate_name"),
        "summary": row.get("summary"),
        "experience_highlights": row.get("experience_highlights") or [],
        "raw_text": row["raw_text"],
    }
