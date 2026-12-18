from __future__ import annotations

import ipaddress
from pathlib import Path
import platform
import re
import subprocess

IP_PATTERN = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")
MAC_PATTERN = re.compile(r"\b([0-9a-fA-F]{1,2}(?:[:-][0-9a-fA-F]{1,2}){5})\b")
ARP_HOST_PATTERN = re.compile(r"^([^\s?]+)\s+\((\d{1,3}(?:\.\d{1,3}){3})\)")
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


def lookup_arp_hostnames(cidr: str) -> dict[str, str]:
    """Return hostnames found in `arp -a` output for IPv4 addresses in the subnet."""
    network = ipaddress.ip_network(cidr, strict=False)
    results: dict[str, str] = {}

    for line in _read_arp_entries():
        match = ARP_HOST_PATTERN.match(line.strip())
        if not match:
            continue
        hostname, ip_str = match.group(1), match.group(2)
        try:
            ip_obj = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        if ip_obj in network and hostname != ip_str:
            results[ip_str] = hostname

    return results


def _parse_local_mac_from_blocks(output: str, local_ip: str) -> str | None:
    """Find the MAC address in the interface block that contains local_ip."""
    blocks = re.split(r"\n(?=\S)", output)
    for block in blocks:
        if local_ip not in block:
            continue
        for line in block.splitlines():
            if not re.search(r"\b(?:ether|lladdr|hwaddr|physical address)\b", line, re.IGNORECASE):
                continue
            mac_match = MAC_PATTERN.search(line)
            if mac_match:
                mac = _normalize_mac(mac_match.group(1))
                if mac not in INVALID_MACS:
                    return mac
    return None


def get_local_mac(local_ip: str) -> str | None:
    """Return the MAC address of the local interface assigned to local_ip."""
    system = platform.system().lower()
    if system == "windows":
        commands = [["ipconfig", "/all"]]
    elif system == "darwin":
        commands = [["ifconfig"]]
    else:
        commands = [["ip", "addr", "show"], ["ifconfig"]]

    for cmd in commands:
        try:
            output = subprocess.check_output(
                cmd,
                text=True,
                stderr=subprocess.DEVNULL,
            )
        except (FileNotFoundError, subprocess.SubprocessError):
            continue
        mac = _parse_local_mac_from_blocks(output, local_ip)
        if mac:
            return mac

    return None
