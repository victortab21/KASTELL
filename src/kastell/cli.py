"""Command-line interface. Every user-facing feature is exposed as a sub-command here."""

from pathlib import Path

import typer

from kastell import __version__, storage
from kastell.classify.llm_client import LLMError
from kastell.config import Settings, load_settings, mask_secret

app = typer.Typer(
    help="KASTELL: which services and companies your devices talk to.",
    no_args_is_help=True,
)
capture_app = typer.Typer(
    help="Capture DNS queries (forwarder, .pcap, JSONL).", no_args_is_help=True
)
data_app = typer.Typer(help="Inspect and delete stored captures.", no_args_is_help=True)
app.add_typer(capture_app, name="capture")
classify_app = typer.Typer(
    help="Label domains with the blocklist and an LLM.", no_args_is_help=True
)
app.add_typer(data_app, name="data")
app.add_typer(classify_app, name="classify")
graph_app = typer.Typer(help="Build and query the RDF knowledge graph.", no_args_is_help=True)
app.add_typer(graph_app, name="graph")
eval_app = typer.Typer(
    help="Measure classification quality against hand labels.", no_args_is_help=True
)
app.add_typer(eval_app, name="eval")


def _db_path(s: Settings) -> Path:
    return s.data_dir / "kastell.sqlite"


def _open_db(s: Settings):
    """Open the database and apply the retention policy every time we touch it."""
    conn = storage.connect(_db_path(s))
    removed = storage.delete_older_than(conn, s.retention_days)
    if removed:
        typer.echo(f"Retention: deleted {removed} records older than {s.retention_days} days.")
    return conn


@app.command()
def version() -> None:
    """Print the installed KASTELL version."""
    typer.echo(f"kastell {__version__}")


@app.command()
def config() -> None:
    """Show the active settings (secrets are masked)."""
    s = load_settings()
    typer.echo(f"LLM endpoint : {s.llm_base_url}")
    typer.echo(f"LLM model    : {s.llm_model}")
    typer.echo(f"LLM enabled  : {s.llm_enabled}")
    typer.echo(f"LLM timeout  : {s.llm_timeout:g} s")
    typer.echo(f"Blocklist    : {s.blocklist_mode}")
    typer.echo(f"LLM API key  : {mask_secret(s.llm_api_key)}")
    typer.echo(f"HMAC key     : {mask_secret(s.hmac_key)}")
    typer.echo(f"Upstream DNS : {s.upstream_dns}")
    typer.echo(f"Data dir     : {s.data_dir}")
    typer.echo(f"Retention    : {s.retention_days} days")


@capture_app.command("serve")
def capture_serve(
    host: str = typer.Option("0.0.0.0", help="Interface to listen on."),
    port: int = typer.Option(53, help="UDP port. Use e.g. 5353 for local testing."),
) -> None:
    """Run the logging DNS forwarder until Ctrl+C."""
    from kastell.capture.dns_forwarder import serve  # imported lazily: needs dnslib

    s = load_settings()
    conn = _open_db(s)
    typer.echo(f"DNS forwarder on {host}:{port} -> {s.upstream_dns}. Ctrl+C to stop.")
    try:
        serve(conn, s.hmac_key, s.upstream_dns, host=host, port=port)
    except KeyboardInterrupt:
        typer.echo("Stopped.")


@capture_app.command("import-pcap")
def capture_import_pcap(path: Path) -> None:
    """Import DNS responses from a .pcap/.pcapng file."""
    from kastell.capture.pcap_import import read_pcap  # imported lazily: scapy is slow to load

    s = load_settings()
    records = read_pcap(path, s.hmac_key)
    n = storage.insert_records(_open_db(s), records)
    typer.echo(f"Imported {n} DNS records from {path}.")


@capture_app.command("import-jsonl")
def capture_import_jsonl(path: Path) -> None:
    """Import records from a JSONL file (e.g. examples/sample_capture.jsonl)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    records = [storage.DnsRecord.from_json(line) for line in lines if line.strip()]
    n = storage.insert_records(_open_db(load_settings()), records)
    typer.echo(f"Imported {n} records from {path}.")


@data_app.command("stats")
def data_stats() -> None:
    """Show how many queries, domains and devices are stored."""
    records = storage.fetch_records(storage.connect(_db_path(load_settings())))
    typer.echo(f"Queries : {len(records)}")
    typer.echo(f"Domains : {len({r.qname for r in records})}")
    typer.echo(f"Devices : {len({r.device_id for r in records})}")


@data_app.command("purge")
def data_purge(yes: bool = typer.Option(False, "--yes", help="Skip the confirmation.")) -> None:
    """Delete ALL stored captures."""
    if not yes:
        typer.confirm("Delete every stored DNS record?", abort=True)
    n = storage.delete_all(storage.connect(_db_path(load_settings())))
    typer.echo(f"Deleted {n} records.")


def _llm_client(s: Settings):
    from kastell.classify.llm_client import LLMClient

    return LLMClient(
        s.llm_base_url,
        s.llm_api_key,
        s.llm_model,
        json_mode=s.llm_json_mode,
        max_tokens=s.llm_max_tokens,
        timeout=s.llm_timeout,
    )


def _llm_failed(err: Exception) -> None:
    typer.echo(f"LLM error: {err}", err=True)
    typer.echo("Check LLM_BASE_URL, LLM_MODEL and LLM_API_KEY with `kastell config`.", err=True)
    raise typer.Exit(code=1)


def _blocklist_path(s: Settings) -> Path:
    """Use the full list if it was downloaded, otherwise the small bundled sample."""
    full = s.data_dir / "blocklist.txt"
    return full if full.exists() else Path("examples/blocklist_sample.txt")


@data_app.command("summary")
def data_summary(top: int = typer.Option(10, help="How many domains to list.")) -> None:
    """Normalise stored queries: drop noise, group by domain, flag known trackers."""
    from collections import Counter

    from kastell.classify.blocklist import load_blocklist
    from kastell.normalize import normalize

    s = load_settings()
    records = storage.fetch_records(storage.connect(_db_path(s)))
    blocklist = load_blocklist(_blocklist_path(s))
    queries = normalize(records, blocklist)
    if not queries:
        typer.echo("No queries stored yet. To load the synthetic demo data, run:")
        typer.echo("  kastell capture import-jsonl examples/sample_capture.jsonl")
        raise typer.Exit()

    tracked = sum(q.on_blocklist for q in queries)
    typer.echo(f"Queries        : {len(records)} ({len(records) - len(queries)} noise dropped)")
    typer.echo(f"Domains        : {len({q.domain for q in queries})} registrable domains")
    typer.echo(f"Ads / tracking : {tracked / len(queries):.0%} of queries (blocklist)")
    typer.echo(f"\nTop {top} domains:")
    counts = Counter(q.domain for q in queries)
    # A domain can mix both: tiktok.com (app) and ads.tiktok.com (ads) share "tiktok.com".
    listed = Counter(q.domain for q in queries if q.on_blocklist)
    for domain, n in counts.most_common(top):
        flag = f"  ({listed[domain]} on blocklist)" if listed[domain] else ""
        typer.echo(f"  {n:5}  {domain}{flag}")


@classify_app.command("run")
def classify_run(
    no_llm: bool = typer.Option(False, "--no-llm", help="Only use the cache and the blocklist."),
) -> None:
    """Classify every host name seen in the stored queries (cache -> blocklist -> LLM)."""
    from kastell.classify.blocklist import load_blocklist
    from kastell.classify.cache import LabelCache
    from kastell.classify.classifier import classify_domains
    from kastell.normalize import normalize

    s = load_settings()
    blocklist = load_blocklist(_blocklist_path(s))
    records = storage.fetch_records(storage.connect(_db_path(s)))
    hosts = [q.qname for q in normalize(records, blocklist)]

    use_llm = s.llm_enabled and not no_llm
    client = _llm_client(s) if use_llm else None
    if use_llm:
        typer.echo(f"Using LLM {s.llm_model} at {s.llm_base_url}")
    try:
        stats = classify_domains(
            hosts,
            LabelCache(_db_path(s)),
            client,
            blocklist,
            batch_size=s.llm_batch_size,
            blocklist_mode=s.blocklist_mode,
            model_name=s.llm_model,
        )
    except LLMError as err:
        _llm_failed(err)
    typer.echo(f"Host names      : {len(set(hosts))}")
    typer.echo(f"From cache      : {stats.from_cache}")
    typer.echo(f"From blocklist  : {stats.from_blocklist}")
    if stats.hinted:
        typer.echo(f"Blocklist hints : {stats.hinted} (checked by the LLM)")
    typer.echo(f"From LLM        : {stats.from_llm} ({stats.llm_calls} LLM calls)")
    if stats.failed:
        typer.echo(f"Unclassified    : {len(stats.failed)}: {', '.join(stats.failed[:5])}...")


@classify_app.command("seed")
def classify_seed(path: Path = Path("examples/domain_labels.jsonl")) -> None:
    """Load ready-made labels (JSONL) into the cache, e.g. for the offline demo."""
    from kastell.classify.cache import LabelCache
    from kastell.classify.models import DomainLabel

    lines = path.read_text(encoding="utf-8").splitlines()
    labels = [DomainLabel.model_validate_json(line) for line in lines if line.strip()]
    LabelCache(_db_path(load_settings())).put(labels, source="manual")
    typer.echo(f"Loaded {len(labels)} labels from {path}.")


@classify_app.command("export")
def classify_export(
    path: Path = Path("labels_export.jsonl"),
    only_llm: bool = typer.Option(True, help="Export only labels that came from the LLM."),
) -> None:
    """Write cached labels to JSONL, e.g. to bring server results back to the laptop."""
    from kastell.classify.cache import LabelCache

    rows = [
        lb.model_dump_json()
        for lb, source in LabelCache(_db_path(load_settings())).all()
        if source == "llm" or not only_llm
    ]
    path.write_text("".join(r + "\n" for r in rows), encoding="utf-8")
    typer.echo(f"Wrote {len(rows)} labels to {path}.")


@classify_app.command("show")
def classify_show() -> None:
    """List every cached label."""
    from kastell.classify.cache import LabelCache

    for label, source in LabelCache(_db_path(load_settings())).all():
        typer.echo(
            f"{label.domain:35} {label.category:16} {label.company:22} "
            f"{label.confidence:.2f}  [{source}]"
        )


@eval_app.command("run")
def eval_run(
    labels_path: Path = typer.Option("eval/labels.csv", "--labels"),
    no_llm: bool = typer.Option(False, "--no-llm", help="Only evaluate the blocklist."),
    save: bool = typer.Option(False, "--save", help="Append the rows to eval/results.md."),
) -> None:
    """Compare the blocklist and the LLM against eval/labels.csv."""
    import re

    from kastell import evaluate
    from kastell.classify.blocklist import is_listed, load_blocklist
    from kastell.classify.cache import LabelCache
    from kastell.classify.classifier import classify_domains

    s = load_settings()
    gold = evaluate.load_labels(labels_path)
    if not gold:
        typer.echo(f"No labels yet: fill in the 'category' column of {labels_path}.")
        raise typer.Exit(code=1)
    blocklist_file = _blocklist_path(s)
    if blocklist_file.name == "blocklist_sample.txt":
        typer.echo("Warning: using the small sample blocklist. Run scripts/fetch_blocklist.py.")
    blocklist = load_blocklist(blocklist_file)

    listed = {d for d in gold if is_listed(d, blocklist)}
    rows = [
        evaluate.results_row(
            "Blocklist only", len(gold), None, evaluate.tracker_detection(listed, gold)
        )
    ]

    if s.llm_enabled and not no_llm:
        # One cache per model, so comparing two models never mixes their answers.
        safe_model = re.sub(r"[^A-Za-z0-9._-]", "_", s.llm_model)
        cache = LabelCache(s.data_dir / f"eval-{safe_model}.sqlite")
        client = _llm_client(s)
        stats = classify_domains(
            list(gold), cache, client, blocklist, blocklist_mode="ignore", model_name=s.llm_model
        )
        # Same model, but it is told which domains are on the blocklist (the default mode).
        # Separate cache: the hint changes the prompt, so the answers can differ.
        hint_cache = LabelCache(s.data_dir / f"eval-{safe_model}-hint.sqlite")
        hint_stats = classify_domains(
            list(gold), hint_cache, client, blocklist, blocklist_mode="hint", model_name=s.llm_model
        )
        typer.echo(
            f"LLM calls: {stats.llm_calls + hint_stats.llm_calls}, "
            f"unclassified: {len(stats.failed) + len(hint_stats.failed)}"
        )
        llm = {lb.domain: lb.category for lb, _ in cache.all()}
        llm_flags = {d for d, c in llm.items() if c == evaluate.TRACKING}
        rows.append(
            evaluate.results_row(
                f"LLM ({s.llm_model})",
                len(gold),
                evaluate.accuracy(llm, gold),
                evaluate.tracker_detection(llm_flags, gold),
            )
        )
        # Shortcut mode: blocklist hits are trackers, the LLM decides the rest.
        combined = {d: (evaluate.TRACKING if d in listed else llm.get(d, "")) for d in gold}
        combined_flags = {d for d, c in combined.items() if c == evaluate.TRACKING}
        rows.append(
            evaluate.results_row(
                f"Blocklist shortcut + LLM ({s.llm_model})",
                len(gold),
                evaluate.accuracy(combined, gold),
                evaluate.tracker_detection(combined_flags, gold),
            )
        )
        # Hint mode: the LLM decides everything, knowing which domains are listed.
        hinted = {lb.domain: lb.category for lb, _ in hint_cache.all()}
        hinted_flags = {d for d, c in hinted.items() if c == evaluate.TRACKING}
        rows.append(
            evaluate.results_row(
                f"Blocklist hint + LLM ({s.llm_model})",
                len(gold),
                evaluate.accuracy(hinted, gold),
                evaluate.tracker_detection(hinted_flags, gold),
            )
        )

    typer.echo(evaluate.TABLE_HEADER)
    for row in rows:
        typer.echo(row)
    if save:
        with open("eval/results.md", "a", encoding="utf-8") as f:
            f.write("\n".join(rows) + "\n")
        typer.echo("Rows appended to eval/results.md")


def _warn_unclassified(queries, labels) -> None:
    """Remind the user to classify: without labels there are no categories or companies."""
    hosts = {q.qname for q in queries}
    missing = len(hosts - labels.keys())
    if missing:
        typer.echo(
            f"Warning: {missing} of {len(hosts)} domains are not classified yet, so they have"
            " no category or company. Run `kastell classify run` first."
        )


def _load_graph(s: Settings, warn: bool = False):
    """Stored queries + cached labels -> RDF graph."""
    from kastell.classify.blocklist import load_blocklist
    from kastell.classify.cache import LabelCache
    from kastell.graph.build import build_graph
    from kastell.normalize import normalize

    records = storage.fetch_records(storage.connect(_db_path(s)))
    queries = normalize(records, load_blocklist(_blocklist_path(s)))
    labels = {lb.domain: lb for lb, _ in LabelCache(_db_path(s)).all()}
    if warn:
        _warn_unclassified(queries, labels)
    return build_graph(queries, labels)


@graph_app.command("build")
def graph_build(out: Path = Path("data/graph.ttl")) -> None:
    """Build the graph and save it as Turtle (.ttl)."""
    g = _load_graph(load_settings())
    out.parent.mkdir(parents=True, exist_ok=True)
    g.serialize(destination=out, format="turtle")
    typer.echo(f"Wrote {len(g)} triples to {out}")


@graph_app.command("query")
def graph_query(
    sparql: str = typer.Argument("", help="A SPARQL SELECT/ASK query."),
    example: str = typer.Option("", help="Run a named example instead (see --list)."),
    list_examples: bool = typer.Option(False, "--list", help="List the example queries."),
) -> None:
    """Run a read-only SPARQL query on the graph."""
    from kastell.graph import sparql as sp
    from kastell.graph.examples import EXAMPLES

    if list_examples:
        for name in EXAMPLES:
            typer.echo(name)
        return
    query = EXAMPLES[example] if example else sparql
    if not query:
        typer.echo("Give a query or --example NAME (see --list).")
        raise typer.Exit(code=1)
    try:
        result = sp.run(_load_graph(load_settings()), query)
    except sp.UnsafeQuery as err:
        typer.echo(f"Refused: {err}")
        raise typer.Exit(code=1) from err
    if isinstance(result, bool):
        typer.echo(result)
        return
    for row in result:
        typer.echo("  ".join(f"{k}={v}" for k, v in row.items()))


@app.command()
def ask(
    question: str = typer.Argument("", help='E.g. "Which device contacted the most trackers?"'),
    benchmark: bool = typer.Option(False, help="Score the LLM on the 10 benchmark questions."),
) -> None:
    """Ask a question in natural language: the LLM writes SPARQL, KASTELL runs it."""
    from kastell.graph.nl_query import ask as nl_ask
    from kastell.graph.nl_questions import QUESTIONS, is_correct

    s = load_settings()
    if not s.llm_enabled:
        typer.echo("LLM_ENABLED is false: questions need an LLM.")
        raise typer.Exit(code=1)
    if benchmark:
        # The expected answers refer to the synthetic demo graph, not to your own data.
        import tempfile

        from kastell.graph.nl_questions import benchmark_graph

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            graph = benchmark_graph(Path(tmp))
        typer.echo("Benchmark on the synthetic demo dataset (your own data is not used).")
    else:
        graph = _load_graph(s)
    client = _llm_client(s)

    try:
        if benchmark:
            correct = 0
            for item in QUESTIONS:
                out = nl_ask(item["question"], graph, client)
                ok = is_correct(out.result, item["expected"])
                correct += ok
                typer.echo(f"[{'OK ' if ok else 'BAD'}] {item['question']}")
                if not ok:
                    typer.echo(f"      SPARQL: {' '.join(out.sparql.split())}")
                    typer.echo(f"      got {out.result!r}, expected {item['expected']!r}")
            typer.echo(f"\nExecution accuracy: {correct}/{len(QUESTIONS)} ({s.llm_model})")
            return

        if not question:
            typer.echo('Give a question, e.g. kastell ask "Which device used most video?"')
            raise typer.Exit(code=1)
        out = nl_ask(question, graph, client)
    except LLMError as err:
        _llm_failed(err)
    typer.echo("SPARQL:\n" + out.sparql.strip())
    if out.error:
        typer.echo(f"\nError: {out.error}")
    else:
        rows = out.result if isinstance(out.result, bool) else out.result[:10]
        typer.echo(f"\nResult: {rows}")
    typer.echo(f"\nAnswer: {out.answer}")


@app.command()
def report(
    out: Path = Path("data/report.html"),
    no_llm: bool = typer.Option(False, "--no-llm", help="Template summaries, no LLM."),
    es: bool = typer.Option(False, "--es", help="LLM summaries in Spanish (castellano)."),
    warn: bool = typer.Option(True, hidden=True),  # `informe` already warned
) -> None:
    """Generate the static HTML report (open it in any browser)."""
    from kastell.classify.blocklist import load_blocklist
    from kastell.classify.cache import LabelCache
    from kastell.normalize import normalize
    from kastell.report.build import build_report, load_device_names

    s = load_settings()
    records = storage.fetch_records(storage.connect(_db_path(s)))
    if not records:
        typer.echo(
            "No queries stored yet. Try: kastell capture import-jsonl examples/sample_capture.jsonl"
        )
        raise typer.Exit(code=1)
    queries = normalize(records, load_blocklist(_blocklist_path(s)))
    labels = {lb.domain: lb for lb, _ in LabelCache(_db_path(s)).all()}
    if warn:
        _warn_unclassified(queries, labels)
    client = _llm_client(s) if s.llm_enabled and not no_llm else None
    investigation = _load_investigation(s)
    build_report(
        queries,
        labels,
        out,
        client,
        investigation,
        load_device_names(),
        language="es" if es else "en",
    )
    typer.echo(f"Report written to {out}")
    if investigation is None:
        typer.echo("Tip: run `kastell informe` to add an LLM analysis of the whole graph.")


def _investigation_path(s: Settings) -> Path:
    return s.data_dir / "informe.json"


def _load_investigation(s: Settings) -> dict | None:
    import json

    path = _investigation_path(s)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


@app.command()
def informe(
    steps: int = typer.Option(6, help="How many SPARQL queries the analyst may run."),
    min_steps: int = typer.Option(
        3, help="Queries the analyst must run before it may stop (capped at --steps)."
    ),
    es: bool = typer.Option(False, "--es", help="Write the report in Spanish (castellano)."),
    out: Path = Path("data/report.html"),
) -> None:
    """Let the LLM explore the whole graph, then write its findings into the report."""
    import json

    from kastell.graph.analyst import investigate

    s = load_settings()
    if not s.llm_enabled:
        typer.echo("LLM_ENABLED is false: the analyst needs an LLM.")
        raise typer.Exit(code=1)
    typer.echo(f"Analyst: {s.llm_model}. This can take a few minutes...")
    try:
        inv = investigate(
            _load_graph(s, warn=True),
            _llm_client(s),
            max_steps=steps,
            min_steps=min_steps,
            log=typer.echo,
            language="es" if es else "en",
        )
    except LLMError as err:
        _llm_failed(err)
    data = {"model": s.llm_model, "findings": inv.findings.model_dump(), "steps": inv.steps}
    path = _investigation_path(s)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    typer.echo(f"Findings saved to {path}")
    for finding in inv.findings.key_findings:
        typer.echo(f"  - {finding}")
    report(out=out, no_llm=False, es=es, warn=False)


@app.command()
def demo(out_dir: Path = Path("data/demo")) -> None:
    """Run the whole pipeline on the synthetic dataset: offline, no LLM, one command."""
    import os

    # The demo uses its own folder and never calls an LLM, so it cannot touch real data
    # or send anything over the network.
    os.environ["KASTELL_DATA_DIR"] = str(out_dir)
    os.environ["LLM_ENABLED"] = "false"
    s = load_settings()
    if _db_path(s).exists():
        _db_path(s).unlink()  # start from scratch every time

    typer.echo("1/5 Loading the synthetic capture...")
    capture_import_jsonl(Path("examples/sample_capture.jsonl"))
    typer.echo("2/5 Normalising and summarising...")
    data_summary(top=5)
    typer.echo("3/5 Classifying (seed labels + tracker blocklist, no LLM)...")
    classify_seed(Path("examples/domain_labels.jsonl"))
    classify_run(no_llm=True)
    typer.echo("4/5 Building the knowledge graph...")
    graph_build(out=out_dir / "graph.ttl")
    graph_query(sparql="", example="trackers_per_device", list_examples=False)
    typer.echo("5/5 Writing the report...")
    report(out=out_dir / "report.html", no_llm=True)
    typer.echo(f"\nDone. Open {out_dir / 'report.html'} in your browser.")


if __name__ == "__main__":
    app()
