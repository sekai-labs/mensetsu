"""Orchestration workflow service package."""
from src.orchestration.shared import DEFINITIONS as DEFINITIONS
from src.orchestration.shared import get_ledger as get_ledger
from src.orchestration.shared import job_queue as job_queue

from .commands import WorkflowCommandsMixin
from .learning_commands import WorkflowLearningCommandsMixin
from .queries import WorkflowQueriesMixin


class WorkflowService(
    WorkflowCommandsMixin,
    WorkflowLearningCommandsMixin,
    WorkflowQueriesMixin,
):
    """Workflow control plane service combining commands and queries."""
