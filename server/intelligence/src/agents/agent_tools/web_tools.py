"""Web search and source reading tools."""
import json
from datetime import datetime, timezone
from typing import Any

import httpx
from langchain_core.tools import tool

from src.agents import agent_tools as agent_tools
from src.agents.registry import registry
from src.agents.runtime_support import (
    MAX_CONSECUTIVE_NOT_FOUND,
    SEARCH_QUOTA_BASE,
    SEARCH_QUOTA_MIN_SAVES,
    SEARCH_QUOTA_PER_SAVE,
    current_agent_id_var,
)
from src.contracts.v1 import (
    AgentExecution,
)
from src.fetcher.ssrf_client import PlaceholderDomainError
from src.orchestration.sanitizer import sanitize_data

from .helpers import (
    READ_SOURCE_ALIASES,
    ReadSourceArgs,
    contain_untrusted_text,
    normalize_tool_args,
)


def build_web_tools(
    runtime_obj: Any,
    execution: AgentExecution,
    search_calls: list[int],
    fetched_docs: dict[str, tuple[str, datetime, str]],
) -> list[Any]:
    @tool(
        description="Search the web for company engineering blogs, architectures, and tech stack."
    )
    async def web_search(query: str) -> str:
        """Search the web, enforcing per-agent permissions and quotas.

        Results are SSRF-filtered and wrapped as untrusted content. Each
        call counts against a quota that grows as evidence is saved.

        Args:
            query: Free-text search query.

        Returns:
            JSON search results, an explicit quota/block message, or an
            ``Error:`` string the model can act on.
        """

        curr_agent = current_agent_id_var.get()
        if curr_agent:
            try:
                agent_defn = registry.get(curr_agent)
                if "web_search" not in agent_defn.allowed_tools:
                    return f"Error: Tool 'web_search' is not allowed for agent '{curr_agent}'."
            except KeyError:
                pass

        clean_q = sanitize_data(query).strip()
        if not clean_q:
            return "Error: web_search requires a non-empty query."
        from src.agents.schemas import current_execution_saved_evidence_ids_var

        saves = len(current_execution_saved_evidence_ids_var.get() or [])
        quota = SEARCH_QUOTA_BASE + (
            saves * SEARCH_QUOTA_PER_SAVE if saves >= SEARCH_QUOTA_MIN_SAVES else 0
        )
        if search_calls[0] >= quota:
            return (
                "Search quota reached: read_source a result you already found and "
                "save_evidence before searching again."
            )
        search_calls[0] += 1
        execution.budgets_used.external_requests += 1
        try:
            results = await runtime_obj.get_search_engine().search_web(clean_q, limit=8)
        except Exception as se:
            return f"Error: web search failed for '{clean_q}': {se}"
        usable = []
        for r in results:
            try:
                agent_tools.reject_placeholder_domain(r.url)
                await agent_tools.validate_url_for_ssrf(r.url)
            except Exception:
                continue
            usable.append(
                {"title": r.title, "url": r.url, "snippet": r.snippet, "provider": r.provider}
            )
        if not usable:
            if getattr(runtime_obj.get_search_engine(), "last_search_blocked", False):
                return (
                    "Search providers unavailable: all external search engines are blocked or unreachable. "
                    "Do not retry web_search. Proceed directly with reading company URLs and known sources via read_source."
                )
            return f"No results for '{clean_q}'. Refine the query with the company name or a specific technology."
        usable_json = json.dumps(usable)
        return contain_untrusted_text(usable_json, label="EXTERNAL_SEARCH_RESULTS")

    not_found_streak = [0]

    @tool(
        description=(
            "Fetch and parse clean text from a web URL. Argument: url (also accepted: link, source_url, source). "
            "Only use URLs from web_search results or the workspace's provided company URLs; never guess URLs."
        ),
        args_schema=ReadSourceArgs,
    )
    async def read_source(**raw_args: Any) -> str:
        """Fetch one URL and return sanitized page text for the agent.

        The URL is checked for placeholders and SSRF risk before fetching;
        consecutive 404s trip a stop-guessing guard. Fetched documents are
        cached per execution so ``save_evidence`` can verify snippets.

        Args:
            **raw_args: Tool arguments accepting the URL under any alias.

        Returns:
            Untrusted-wrapped page text, or an ``Error:`` string describing
            why the fetch was refused or failed.
        """
        args, arg_error = normalize_tool_args("read_source", raw_args, READ_SOURCE_ALIASES)
        if arg_error:
            return arg_error
        url = args["url"]

        if not_found_streak[0] >= MAX_CONSECUTIVE_NOT_FOUND:
            return (
                f"Error: {not_found_streak[0]} consecutive reads returned 404. Stop guessing URLs. "
                "Only read URLs that appear in web_search results or the provided company URLs."
            )
        try:
            agent_tools.reject_placeholder_domain(url)
        except PlaceholderDomainError as pe:
            return f"Error: refused to read {url}. {pe}"
        try:
            await agent_tools.validate_url_for_ssrf(url)
            fetcher = agent_tools.SafeResearchFetcher()
            title, markdown = await fetcher.fetch_clean_text(url)
        except httpx.HTTPStatusError as he:
            if he.response.status_code == 404:
                not_found_streak[0] += 1
                return (
                    f"Error reading {url}: 404 Not Found ({not_found_streak[0]} consecutive). "
                    "This URL does not exist; pick a URL from your search results instead of guessing."
                )
            not_found_streak[0] = 0
            return f"Error reading {url}: HTTP {he.response.status_code}"
        except Exception as e:
            return f"Error reading {url}: {e}"
        not_found_streak[0] = 0
        retrieved_at = datetime.now(timezone.utc)
        norm_url = url.strip().rstrip("/")
        fetched_docs[norm_url] = (markdown, retrieved_at, title)
        raw_content = f"Title: {title}\n\n{markdown[:3000]}"
        return contain_untrusted_text(raw_content, label="EXTERNAL_SOURCE_CONTENT")

    return [web_search, read_source]
