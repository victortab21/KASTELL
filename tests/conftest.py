"""Shared fixtures."""

import pytest

from kastell.graph.nl_questions import benchmark_graph


@pytest.fixture(scope="session")
def synthetic_graph(tmp_path_factory):
    """The graph the offline demo builds: synthetic queries + seed labels + blocklist."""
    return benchmark_graph(tmp_path_factory.mktemp("cache"))
