import logging
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

logger = logging.getLogger("mensetsu.agents.registry")


class AgentDefinition(BaseModel):
    id: str
    name: str
    description: str
    allowed_tools: list[str] = Field(default_factory=list)
    delegation_permissions: list[str] = Field(default_factory=list)
    tool_calls_budget: int = 50
    model_calls_budget: int = 50
    tokens_in_budget: int = 120000
    tokens_out_budget: int = 24000
    wall_time_seconds: int = 360
    llm_request_timeout_s: float = Field(default=90.0, gt=0)
    max_concurrency: int = Field(default=3, ge=1)
    unrecoverable_side_effects: bool = Field(
        default=False,
        description=(
            "True when the role can perform work that must not be retried or delegated "
            "after an uncertain failure."
        ),
    )
    instructions: str = ""


class AgentRegistry:
    def __init__(self, agents_dir: Path | None = None):
        """Load all agent definitions from disk.

        Args:
            agents_dir: Directory containing one subdirectory per agent;
                defaults to the repository ``agents`` directory.

        Raises:
            RuntimeError: If the directory is missing or any definition is
                invalid (propagated from :meth:`reload`).
        """
        self.agents_dir = agents_dir or (Path(__file__).resolve().parents[2] / "agents")
        self._agents: dict[str, AgentDefinition] = {}
        self.reload()

    def reload(self) -> None:
        """Rebuild the registry from disk, failing closed on any inconsistency.

        Each agent subdirectory must contain ``agent.yaml`` and a non-empty
        ``instructions.md``. Duplicate ids, unknown allowed tools, and unknown
        delegation targets are rejected so configuration errors surface at
        startup rather than mid-run.

        Raises:
            RuntimeError: If the directory or a required file is missing,
                instructions are empty, an id is duplicated, or a tool or
                delegation target is unknown.
        """
        self._agents.clear()
        if not self.agents_dir.exists():
            raise RuntimeError(
                f"Agents directory {self.agents_dir} does not exist. Failing closed at startup."
            )

        KNOWN_TOOLS = {
            "web_search",
            "read_source",
            "save_evidence",
            "save_finding",
            "update_notes",
            "delegate_task",
        }

        for subdir in self.agents_dir.iterdir():
            if subdir.is_dir():
                yaml_file = subdir / "agent.yaml"
                md_file = subdir / "instructions.md"
                if not yaml_file.exists():
                    raise RuntimeError(f"Agent directory {subdir} is missing agent.yaml.")
                if not md_file.exists():
                    raise RuntimeError(f"Agent directory {subdir} is missing instructions.md.")

                data = yaml.safe_load(yaml_file.read_text(encoding="utf-8"))
                instructions = md_file.read_text(encoding="utf-8").strip()
                if not instructions:
                    raise RuntimeError(f"Agent {subdir} instructions.md is empty.")

                defn = AgentDefinition(**data, instructions=instructions)

                if defn.id in self._agents:
                    raise RuntimeError(f"Duplicate agent id '{defn.id}' in {subdir}.")

                for tool in defn.allowed_tools:
                    if tool not in KNOWN_TOOLS:
                        raise RuntimeError(f"Agent {defn.id} declares unknown tool '{tool}'.")

                self._agents[defn.id] = defn

        for defn in self._agents.values():
            for target in defn.delegation_permissions:
                if target not in self._agents:
                    raise RuntimeError(
                        f"Agent {defn.id} has unknown delegation permission '{target}'."
                    )

    def get(self, agent_id: str) -> AgentDefinition:
        """Look up a registered agent definition by id.

        Args:
            agent_id: Registered agent identifier.

        Returns:
            The matching definition.

        Raises:
            KeyError: If no agent with that id is registered.
        """
        if agent_id not in self._agents:
            raise KeyError(f"Unknown agent '{agent_id}'. Must be a registered agent.")
        return self._agents[agent_id]

    def list_all(self) -> list[AgentDefinition]:
        """Return every registered agent definition.

        Returns:
            A new list in directory-load order; the registry is not exposed.
        """
        return list(self._agents.values())


registry = AgentRegistry()
