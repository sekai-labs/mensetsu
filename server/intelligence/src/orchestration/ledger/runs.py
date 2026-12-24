"""Run persistence mixin."""
from .run_mutations import RunMutationsMixin
from .run_queries import RunQueriesMixin


class RunMixin(RunMutationsMixin, RunQueriesMixin):
    """Combined run read/write ledger operations."""
