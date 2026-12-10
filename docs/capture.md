# Capturing DNS queries

KASTELL only sees the DNS queries of devices whose owners **chose** to use it as their DNS
server. Pointing a device's DNS setting at KASTELL is the act of consent (opt-in).

## Option A: the logging DNS forwarder (real network)

1. Create `.env` from `.env.example` and set a random `KASTELL_HMAC_KEY`:
   `python -c "import secrets; print(secrets.token_hex(32))"`
2. Start the forwarder on the laptop:
   ```
   kastell capture serve            # port 53, the standard DNS port
   kastell capture serve --port 5353   # for local testing
   ```
   On Windows, allow Python through the firewall when prompted (private networks only).
3. On each participating device, set the DNS server to the laptop's local IP.
4. Check that queries arrive: `kastell data stats`.

Device IPs are replaced by `dev-xxxxxxxxxxxx` (HMAC-SHA256 with your key) **before** being
stored. The raw IP is never written to disk.

### Encrypted DNS bypasses the forwarder

Browsers and phones may send DNS over HTTPS/TLS directly to a public resolver. Those
queries are invisible to KASTELL. On participating devices, turn off:

- Chrome / Edge: Settings → Privacy and security → Security → "Use secure DNS".
- Firefox: Settings → Privacy & Security → "DNS over HTTPS" → Off.
- Android: Settings → Network → Private DNS → Off.
- iPhone: iCloud Private Relay → Off.

## Option B: import a .pcap file

```
kastell capture import-pcap capture.pcapng
```

Only DNS responses are read; nothing else in the file is used.

## Option C: the synthetic dataset (demo and tests)

```
python scripts/make_synthetic.py
kastell capture import-jsonl examples/sample_capture.jsonl
```

## Retention and deletion

Captured records older than `KASTELL_RETENTION_DAYS` (default 7) are deleted every time
KASTELL opens the database. Delete everything with `kastell data purge`.
