"""Extract DNS records from a .pcap/.pcapng file (Wireshark, tcpdump).

We read DNS *responses* only: a response contains the question (qname, qtype) and the
answers (IPs), and its destination is the device that asked. Packet payloads other
than DNS are ignored, and the device IP is pseudonymised immediately.
"""

from datetime import UTC, datetime
from pathlib import Path

from scapy.layers.dns import DNS, dnsqtypes
from scapy.layers.inet import IP
from scapy.layers.inet6 import IPv6
from scapy.utils import PcapReader

from kastell.privacy import pseudonymize
from kastell.storage import DnsRecord

A, AAAA = 1, 28


def read_pcap(path: str | Path, hmac_key: str) -> list[DnsRecord]:
    records = []
    with PcapReader(str(path)) as packets:
        for pkt in packets:
            if not pkt.haslayer(DNS):
                continue
            dns = pkt[DNS]
            if dns.qr != 1 or not dns.qd:  # qr == 1 means "this is a response"
                continue
            ip_layer = pkt[IP] if pkt.haslayer(IP) else pkt[IPv6] if pkt.haslayer(IPv6) else None
            if ip_layer is None:
                continue
            question = dns.qd[0]
            answers = [rr.rdata for rr in (dns.an or []) if rr.type in (A, AAAA)]
            records.append(
                DnsRecord(
                    timestamp=datetime.fromtimestamp(float(pkt.time), UTC),
                    device_id=pseudonymize(ip_layer.dst, hmac_key),
                    qname=question.qname.decode(errors="replace"),
                    qtype=dnsqtypes.get(question.qtype, str(question.qtype)),
                    response_ips=[str(ip) for ip in answers],
                    source="pcap",
                )
            )
    return records
