import pytest

from src.agents.registry import AgentDefinition, AgentRegistry


def test_registry_strict_validation():

    registry = AgentRegistry()
    with pytest.raises(KeyError):
        registry.get("nonexistent-agent-id")

    agents = registry.list_all()
    assert len(agents) >= 9
    assert all(isinstance(agent, AgentDefinition) for agent in agents)
    assert all(agent.instructions.strip() for agent in agents)
    tool_free_agents = {
        "advisor",
        "curriculum",
        "evidence-evaluator",
        "interview-generation",
        "lesson-writer",
        "planner",
        "session-writer",
    }
    for agent in agents:
        if agent.id in tool_free_agents:
            assert agent.allowed_tools == []
            continue
        assert agent.allowed_tools
        for tool_name in agent.allowed_tools:
            assert tool_name in (
                "web_search",
                "read_source",
                "save_evidence",
                "save_finding",
                "update_notes",
                "delegate_task",
            )
        assert "evaluate_findings" not in agent.allowed_tools


def test_registry_rejects_duplicate_role_ids(tmp_path):
    for directory in ("first", "second"):
        role = tmp_path / directory
        role.mkdir()
        (role / "agent.yaml").write_text(
            "id: duplicated\nname: Duplicate\ndescription: duplicate role\n",
            encoding="utf-8",
        )
        (role / "instructions.md").write_text("Do scoped work.", encoding="utf-8")

    with pytest.raises(RuntimeError, match="Duplicate agent id"):
        AgentRegistry(agents_dir=tmp_path)
