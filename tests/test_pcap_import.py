from scapy.layers.dns import DNS, DNSQR, DNSRR
from scapy.layers.inet import IP, UDP
from scapy.utils import wrpcap

from kastell.capture.pcap_import import read_pcap
from kastell.privacy import pseudonymize


def test_reads_dns_responses_and_pseudonymises(tmp_path):
    query = (
        IP(src="10.0.0.5", dst="10.0.0.1")
        / UDP(dport=53)
        / DNS(rd=1, qd=DNSQR(qname="example.com"))
    )
    response = (
        IP(src="10.0.0.1", dst="10.0.0.5")
        / UDP(sport=53)
        / DNS(
            qr=1, qd=DNSQR(qname="example.com"), an=DNSRR(rrname="example.com", rdata="192.0.2.7")
        )
    )
    pcap = tmp_path / "test.pcap"
    wrpcap(str(pcap), [query, response])

    records = read_pcap(pcap, hmac_key="k")

    assert len(records) == 1  # only the response is kept
    rec = records[0]
    assert rec.qname.rstrip(".") == "example.com"
    assert rec.qtype == "A"
    assert rec.response_ips == ["192.0.2.7"]
    assert rec.device_id == pseudonymize("10.0.0.5", "k")
