"""Agent execution, delegation, and tool invocation persistence."""
from src.orchestration.ledger.delegations import DelegationMixin
from src.orchestration.ledger.execution_reads import ExecutionReadMixin
from src.orchestration.ledger.execution_writes import ExecutionWriteMixin
from src.orchestration.ledger.terminal_sweeps import TerminalSweepMixin
from src.orchestration.ledger.tool_invocations import ToolInvocationMixin


class ExecutionMixin(
    ExecutionReadMixin,
    ExecutionWriteMixin,
    ToolInvocationMixin,
    DelegationMixin,
    TerminalSweepMixin,
):
    """Agent execution, delegation, and tool invocation persistence."""
