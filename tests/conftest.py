"""Shared fixtures."""

from pathlib import Path

import pytest

from kastell.classify.blocklist import load_blocklist
from kastell.classify.cache import LabelCache
from kastell.classify.classifier import classify_domains
from kastell.classify.models import DomainLabel
from kastell.graph.build import build_graph
from kastell.normalize import normalize
from kastell.storage import DnsRecord


@pytest.fixture(scope="session")
def synthetic_graph(tmp_path_factory):
    """The graph the offline demo builds: synthetic queries + seed labels + blocklist."""
    lines = Path("examples/sample_capture.jsonl").read_text(encoding="utf-8").splitlines()
    blocklist = load_blocklist("examples/blocklist_sample.txt")
    queries = normalize([DnsRecord.from_json(x) for x in lines], blocklist)

    cache = LabelCache(tmp_path_factory.mktemp("cache") / "labels.sqlite")
    seed = Path("examples/domain_labels.jsonl").read_text(encoding="utf-8").splitlines()
    cache.put([DomainLabel.model_validate_json(x) for x in seed], source="manual")
    classify_domains([q.qname for q in queries], cache, None, blocklist)  # blocklist labels

    labels = {lb.domain: lb for lb, _ in cache.all()}
    return build_graph(queries, labels)
