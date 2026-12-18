from __future__ import annotations
import ipaddress
from pathlib import Path
import re
import subprocess

IP_PATTERN = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")
MAC_PATTERN = re.compile(r"\b([0-9a-fA-F]{1,2}(?:[:-][0-9a-fA-F]{1,2}){5})\b")
INVALID_MACS = {"00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF"}


def _normalize_mac(mac: str) -> str:
    """Format a MAC address as uppercase colon-separated octets."""
    parts = re.split(r"[:-]", mac)
    return ":".join(part.zfill(2).upper() for part in parts)


def _read_arp_entries() -> list[str]:
    """Read ARP table lines from the operating system."""
    proc_arp = Path("/proc/net/arp")
    if proc_arp.exists():
        return proc_arp.read_text(encoding="utf-8", errors="ignore").splitlines()

    for cmd in (["arp", "-a"], ["ip", "neigh"]):
        try:
            output = subprocess.check_output(
                cmd,
                text=True,
                stderr=subprocess.DEVNULL,
            )
            return output.splitlines()
        except (FileNotFoundError, subprocess.SubprocessError):
            continue

    return []


def lookup_macs(cidr: str) -> dict[str, str]:
    """Return a mapping of IPv4 addresses to MAC addresses in the given subnet."""
    network = ipaddress.ip_network(cidr, strict=False)
    results: dict[str, str] = {}

    for line in _read_arp_entries():
        ip_match = IP_PATTERN.search(line)
        mac_match = MAC_PATTERN.search(line)
        if not ip_match or not mac_match:
            continue

        ip_str = ip_match.group(1)
        mac_str = _normalize_mac(mac_match.group(1))
        if mac_str in INVALID_MACS:
            continue

        try:
            ip_obj = ipaddress.ip_address(ip_str)
        except ValueError:
            continue

        if ip_obj in network:
            results[ip_str] = mac_str

    return results
