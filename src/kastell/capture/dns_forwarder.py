"""A tiny DNS forwarder that logs every query it relays (opt-in capture).

Devices only reach this server if their owner points their DNS setting at it, so
configuring it *is* the consent. Nothing else on the network is intercepted.

Flow for each query:  device -> this forwarder -> upstream DNS (1.1.1.1) -> device
                                      |
                                      +-> DnsRecord (pseudonymised) -> SQLite
"""

import sqlite3
import threading
from datetime import UTC, datetime

from dnslib import QTYPE
from dnslib.proxy import ProxyResolver
from dnslib.server import DNSLogger, DNSServer

from kastell.privacy import pseudonymize
from kastell.storage import DnsRecord, insert_records


class LoggingResolver(ProxyResolver):
    """dnslib's ProxyResolver forwards the query; we only add the logging step."""

    def __init__(self, conn: sqlite3.Connection, hmac_key: str, upstream: str, port: int = 53):
        super().__init__(address=upstream, port=port, timeout=5)
        self.conn = conn
        self.hmac_key = hmac_key
        # dnslib answers each query in its own thread; SQLite connections are not
        # thread-safe, so writes go through a lock.
        self.lock = threading.Lock()

    def resolve(self, request, handler):
        reply = super().resolve(request, handler)
        client_ip = handler.client_address[0]
        record = DnsRecord(
            timestamp=datetime.now(UTC),
            device_id=pseudonymize(client_ip, self.hmac_key),  # raw IP is never stored
            qname=str(request.q.qname),
            qtype=QTYPE[request.q.qtype],
            response_ips=[str(rr.rdata) for rr in reply.rr if rr.rtype in (QTYPE.A, QTYPE.AAAA)],
            source="forwarder",
        )
        with self.lock:
            insert_records(self.conn, [record])
        return reply


def serve(conn, hmac_key: str, upstream: str, host: str = "0.0.0.0", port: int = 53) -> None:
    """Run the forwarder (UDP) until Ctrl+C."""
    resolver = LoggingResolver(conn, hmac_key, upstream)
    # "-request,-reply,..." silences dnslib's own console log: it would print raw IPs.
    logger = DNSLogger("-request,-reply,-truncated,-error,-recv,-send,-data")
    server = DNSServer(resolver, address=host, port=port, logger=logger)
    server.start()  # blocks
