"""
Who is the client, and did it come over https? (ADR-0010)

Requests reach the backend through the frontend container's nginx, which sets
X-Real-IP to its own peer and appends that peer to X-Forwarded-For. The backend port is
not published, so nginx is the only peer.

- Peer of nginx is a TRUSTED_PROXY (the IT's reverse proxy, comma-separated IPs or
  networks): the client is the address that proxy reported (the entry before the last
  one in X-Forwarded-For) and the scheme is its X-Forwarded-Proto.
- Any other peer talks to nginx directly: that peer is the client, over plain http.
- No X-Real-IP (tests, debugging on 127.0.0.1:8010): the peer and the request's own scheme.
  A request from the server itself (loopback, e.g. curl inside the container) counts as
  secure like http://localhost does in browsers.
"""

from __future__ import annotations

import ipaddress
import os
from typing import Mapping, Optional


def trusted_proxies() -> list[ipaddress._BaseNetwork]:
    networks = []
    for item in os.environ.get("TRUSTED_PROXY", "").split(","):
        item = item.strip()
        if not item:
            continue
        try:
            networks.append(ipaddress.ip_network(item, strict=False))
        except ValueError:
            continue
    return networks


def is_trusted(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.strip())
    except ValueError:
        return False
    return any(ip in net for net in trusted_proxies())


def client_info(headers: Mapping[str, str], peer: Optional[str], scheme: str) -> tuple[str, str]:
    """(client IP, scheme) as described above. `headers` lookups are lower-case."""
    real_ip = (headers.get("x-real-ip") or "").strip()
    if not real_ip:
        return peer or "unbekannt", scheme
    if is_trusted(real_ip):
        chain = [x.strip() for x in (headers.get("x-forwarded-for") or "").split(",") if x.strip()]
        ip = chain[-2] if len(chain) >= 2 else real_ip
        proto = (headers.get("x-forwarded-proto") or "http").split(",")[0].strip().lower()
        return ip, proto
    return real_ip, "http"


def loopback_direct(headers: Mapping[str, str], peer: Optional[str]) -> bool:
    """A request on the server itself, straight to the backend (no nginx in between)."""
    if headers.get("x-real-ip") or not peer:
        return False
    try:
        return ipaddress.ip_address(peer).is_loopback
    except ValueError:
        return peer == "localhost"


def insecure_http_allowed() -> bool:
    """AUTH_INSECURE_HTTP=1: development on localhost without https (cookies without Secure)."""
    return os.environ.get("AUTH_INSECURE_HTTP") == "1"
