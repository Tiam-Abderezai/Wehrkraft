from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import socket
from typing import Sequence

from netlib.ports import PortResult


@dataclass(frozen=True)
class HostInfo:
    """Collected discovery and identification data for one IPv4 host."""

    ip: str
    hostname: str = "N/A"
    mac: str = "N/A"
    vendor: str = "Unknown"
    rtt_ms: float | None = None
    ports: tuple[PortResult, ...] = field(default_factory=tuple)
    is_local: bool = False
    is_private_mac: bool = False
    discovery_source: str = "icmp"


def lookup_hostname(
    ip: str,
    arp_hostnames: dict[str, str] | None = None,
) -> str:
    """Resolve a hostname for an IPv4 address via reverse DNS or ARP fallback."""
    try:
        hostname, _, _ = socket.gethostbyaddr(ip)
        cleaned = hostname.strip().rstrip(".")
        if cleaned and cleaned != ip:
            return cleaned
    except (OSError, socket.herror, socket.gaierror):
        pass

    if arp_hostnames and ip in arp_hostnames:
        return arp_hostnames[ip]

    return "N/A"


def lookup_hostnames(
    ips: Sequence[str],
    arp_hostnames: dict[str, str] | None = None,
    max_workers: int = 32,
) -> dict[str, str]:
    """Resolve hostnames concurrently for a sequence of IPv4 addresses."""
    if not ips:
        return {}

    worker_count = max(1, min(max_workers, len(ips)))

    def _resolve(ip: str) -> tuple[str, str]:
        return ip, lookup_hostname(ip, arp_hostnames=arp_hostnames)

    results: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        for ip, name in executor.map(_resolve, ips):
            results[ip] = name

    return results
