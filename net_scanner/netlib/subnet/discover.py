from __future__ import annotations
import ipaddress
import platform
import socket
import subprocess
from concurrent.futures import ThreadPoolExecutor


def get_local_subnet(prefix: int = 24) -> str:
    """Return the local IPv4 subnet in CIDR format."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect(("8.8.8.8", 80))
        local_ip = sock.getsockname()[0]
    network = ipaddress.ip_network(f"{local_ip}/{prefix}", strict=False)
    return str(network)


def _ping_host(ip: str) -> str | None:
    """Ping one IPv4 address. Return the IP if it responds."""
    system = platform.system().lower()
    if system == "windows":
        cmd = ["ping", "-n", "1", "-w", "500", ip]
    elif system == "darwin":
        cmd = ["ping", "-c", "1", "-W", "500", ip]
    else:
        cmd = ["ping", "-c", "1", "-W", "1", ip]

    result = subprocess.run(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return ip if result.returncode == 0 else None


def scan_subnet(cidr: str, max_workers: int = 64) -> list[str]:
    """Scan a subnet and return a sorted list of active IPv4 addresses."""
    network = ipaddress.ip_network(cidr, strict=False)
    hosts = [str(host) for host in network.hosts()]
    active: list[str] = []

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        for ip in executor.map(_ping_host, hosts):
            if ip:
                active.append(ip)

    return sorted(active, key=ipaddress.ip_address)
