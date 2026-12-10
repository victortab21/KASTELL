"""End-to-end test of the forwarder without Internet: a fake upstream DNS runs locally."""

from dnslib import RR, A, DNSRecord
from dnslib.server import BaseResolver, DNSLogger, DNSServer

from kastell import storage
from kastell.capture.dns_forwarder import LoggingResolver
from kastell.privacy import pseudonymize

QUIET = DNSLogger("-request,-reply,-truncated,-error,-recv,-send,-data")


class FakeUpstream(BaseResolver):
    def resolve(self, request, handler):
        reply = request.reply()
        reply.add_answer(RR(request.q.qname, rdata=A("192.0.2.42"), ttl=60))
        return reply


def test_forwarder_relays_and_logs(tmp_path):
    upstream = DNSServer(FakeUpstream(), address="127.0.0.1", port=0, logger=QUIET)
    upstream.start_thread()
    upstream_port = upstream.server.server_address[1]

    conn = storage.connect(tmp_path / "t.sqlite")
    resolver = LoggingResolver(conn, "k", "127.0.0.1", port=upstream_port)
    forwarder = DNSServer(resolver, address="127.0.0.1", port=0, logger=QUIET)
    forwarder.start_thread()
    port = forwarder.server.server_address[1]

    try:
        answer = DNSRecord.parse(
            DNSRecord.question("example.com").send("127.0.0.1", port, timeout=3)
        )
    finally:
        forwarder.stop()
        upstream.stop()

    assert str(answer.rr[0].rdata) == "192.0.2.42"
    [rec] = storage.fetch_records(conn)
    assert rec.qname == "example.com"
    assert rec.response_ips == ["192.0.2.42"]
    assert rec.device_id == pseudonymize("127.0.0.1", "k")
