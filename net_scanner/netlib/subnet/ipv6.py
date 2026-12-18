from __future__ import annotations

from dataclasses import dataclass
import ipaddress
import platform
import re
import subprocess

MAC_PATTERN = re.compile(r"\b([0-9a-fA-F]{1,2}(?:[:-][0-9a-fA-F]{1,2}){5})\b")
INVALID_MACS = {"00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF"}


@dataclass(frozen=True)
class IPv6Neighbor:
    """One IPv6 neighbor discovered on the local network."""

    ip: str
    mac: str
    interface: str


def _normalize_mac(mac: str) -> str:
    """Format a MAC address as uppercase colon-separated octets."""
    parts = re.split(r"[:-]", mac)
    return ":".join(part.zfill(2).upper() for part in parts)


def _extract_ipv6_token(line: str) -> tuple[str | None, str]:
    """Extract an IPv6 address and optional zone interface from a neighbor line."""
    for raw_token in line.split():
        token = raw_token.strip("[](),")
        if ":" not in token or MAC_PATTERN.fullmatch(token):
            continue
        iface = ""
        if "%" in token:
            token, iface = token.split("%", 1)
        try:
            addr = ipaddress.IPv6Address(token)
        except ValueError:
            continue
        if addr.is_multicast or addr.is_loopback or addr.is_unspecified:
            continue
        return str(addr), iface
    return None, ""


NEIGHBOR_STATES = {
    "reachable",
    "stale",
    "permanent",
    "unreachable",
    "probe",
    "delay",
    "incomplete",
    "router",
}


def _extract_interface(line: str, zone_iface: str, fallback_iface: str = "") -> str:
    """Extract the network interface name from a neighbor line."""
    if zone_iface:
        return zone_iface
    dev_match = re.search(r"\bdev\s+(\S+)", line)
    if dev_match:
        return dev_match.group(1)
    if fallback_iface:
        return fallback_iface
    tokens = line.split()
    if len(tokens) >= 3 and MAC_PATTERN.fullmatch(tokens[1]):
        candidate = tokens[2]
        if candidate.lower() not in NEIGHBOR_STATES:
            return candidate
    return ""


def _parse_ipv6_neighbors(lines: list[str]) -> list[IPv6Neighbor]:
    """Parse IPv6 neighbor table lines into unique sorted IPv6Neighbor entries."""
    seen: dict[tuple[str, str], IPv6Neighbor] = {}
    current_iface = ""

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        iface_header = re.match(r"^Interface\s+\d+:\s+(.+)$", stripped, re.IGNORECASE)
        if iface_header:
            current_iface = iface_header.group(1).strip()
            continue

        ip_str, zone_iface = _extract_ipv6_token(stripped)
        if not ip_str:
            continue

        mac_match = MAC_PATTERN.search(stripped)
        if not mac_match:
            continue

        mac_str = _normalize_mac(mac_match.group(1))
        if mac_str in INVALID_MACS:
            continue

        iface = _extract_interface(stripped, zone_iface, fallback_iface=current_iface)
        key = (ip_str, iface)
        seen[key] = IPv6Neighbor(ip=ip_str, mac=mac_str, interface=iface)

    return sorted(
        seen.values(),
        key=lambda item: (ipaddress.IPv6Address(item.ip), item.interface),
    )


def discover_ipv6_neighbors() -> list[IPv6Neighbor]:
    """Read the operating system IPv6 neighbor cache."""
    system = platform.system().lower()
    if system == "windows":
        commands = [["netsh", "interface", "ipv6", "show", "neighbors"]]
    elif system == "darwin":
        commands = [["ndp", "-an"]]
    else:
        commands = [["ip", "-6", "neigh", "show"], ["ndp", "-an"]]

    for cmd in commands:
        try:
            output = subprocess.check_output(
                cmd,
                text=True,
                stderr=subprocess.DEVNULL,
            )
            return _parse_ipv6_neighbors(output.splitlines())
        except (FileNotFoundError, subprocess.SubprocessError):
            continue

    return []
