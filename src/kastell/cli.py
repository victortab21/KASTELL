"""Command-line interface. Every user-facing feature is exposed as a sub-command here."""

from pathlib import Path

import typer

from kastell import __version__, storage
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
app.add_typer(data_app, name="data")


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
        typer.echo("No queries stored yet.")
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


if __name__ == "__main__":
    app()
