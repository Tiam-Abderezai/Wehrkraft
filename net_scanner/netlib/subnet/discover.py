from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import ipaddress
import platform
import re
import socket
import subprocess

RTT_PATTERN = re.compile(r"time[=<]\s*(\d+(?:\.\d+)?)\s*ms", re.IGNORECASE)
HEX_NETMASK_PATTERN = re.compile(r"netmask\s+0x([0-9a-fA-F]{8})")
DEC_NETMASK_PATTERN = re.compile(
    r"(?:netmask|Subnet Mask[^:]*:)\s*(\d{1,3}(?:\.\d{1,3}){3})",
    re.IGNORECASE,
)


def get_local_ip() -> str:
    """Return the primary local IPv4 address."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        return socket.gethostbyname(socket.gethostname())


def _mask_to_prefix(mask: str) -> int | None:
    """Convert a hex or dotted-decimal IPv4 netmask to a CIDR prefix length."""
    try:
        if len(mask) == 8 and all(ch in "0123456789abcdefABCDEF" for ch in mask):
            mask_int = int(mask, 16)
            return ipaddress.IPv4Network(f"0.0.0.0/{ipaddress.IPv4Address(mask_int)}").prefixlen
        return ipaddress.IPv4Network(f"0.0.0.0/{mask}").prefixlen
    except ValueError:
        return None


def _parse_ifconfig_prefix(output: str, local_ip: str) -> int | None:
    """Extract the CIDR prefix for local_ip from ifconfig output."""
    ip_token = f"inet {local_ip}"
    for line in output.splitlines():
        if ip_token not in line:
            continue
        hex_match = HEX_NETMASK_PATTERN.search(line)
        if hex_match:
            return _mask_to_prefix(hex_match.group(1))
        dec_match = DEC_NETMASK_PATTERN.search(line)
        if dec_match:
            return _mask_to_prefix(dec_match.group(1))
    return None


def _parse_ip_addr_prefix(output: str, local_ip: str) -> int | None:
    """Extract the CIDR prefix for local_ip from `ip -o -f inet addr show` output."""
    pattern = re.compile(rf"\binet\s+{re.escape(local_ip)}/(\d{{1,2}})\b")
    match = pattern.search(output)
    if match:
        prefix = int(match.group(1))
        if 0 <= prefix <= 32:
            return prefix
    return None


def _parse_ipconfig_prefix(output: str, local_ip: str) -> int | None:
    """Extract the CIDR prefix for local_ip from Windows ipconfig output."""
    found_ip = False
    for line in output.splitlines():
        if local_ip in line:
            found_ip = True
            continue
        if found_ip:
            match = DEC_NETMASK_PATTERN.search(line)
            if match:
                return _mask_to_prefix(match.group(1))
            if line.strip() == "":
                found_ip = False
    return None


def _detect_prefix_length(local_ip: str) -> int | None:
    """Read the actual IPv4 prefix length for local_ip from the operating system."""
    system = platform.system().lower()
    if system == "windows":
        commands = [(["ipconfig"], _parse_ipconfig_prefix)]
    elif system == "darwin":
        commands = [(["ifconfig"], _parse_ifconfig_prefix)]
    else:
        commands = [
            (["ip", "-o", "-f", "inet", "addr", "show"], _parse_ip_addr_prefix),
            (["ifconfig"], _parse_ifconfig_prefix),
        ]

    for cmd, parser in commands:
        try:
            output = subprocess.check_output(
                cmd,
                text=True,
                stderr=subprocess.DEVNULL,
            )
        except (FileNotFoundError, subprocess.SubprocessError):
            continue
        prefix = parser(output, local_ip)
        if prefix is not None:
            return prefix

    return None


def get_local_subnet(prefix: int | None = None) -> str:
    """Return the local IPv4 subnet in CIDR format."""
    local_ip = get_local_ip()
    resolved_prefix = prefix if prefix is not None else (_detect_prefix_length(local_ip) or 24)
    network = ipaddress.ip_network(f"{local_ip}/{resolved_prefix}", strict=False)
    return str(network)


def _parse_ping_rtt(output: str) -> float | None:
    """Parse ping response time in milliseconds from ping command output."""
    match = RTT_PATTERN.search(output)
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def ping_host_rtt(ip: str, timeout_ms: int = 500) -> tuple[bool, float | None]:
    """Ping one IPv4 address. Return (is_alive, rtt_ms)."""
    system = platform.system().lower()
    if system == "windows":
        cmd = ["ping", "-n", "1", "-w", str(timeout_ms), ip]
    elif system == "darwin":
        cmd = ["ping", "-c", "1", "-W", str(timeout_ms), ip]
    else:
        timeout_sec = max(1, (timeout_ms + 999) // 1000)
        cmd = ["ping", "-c", "1", "-W", str(timeout_sec), ip]

    result = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return False, None
    return True, _parse_ping_rtt(result.stdout or "")


def _ping_host(ip: str) -> str | None:
    """Ping one IPv4 address. Return the IP if it responds."""
    alive, _ = ping_host_rtt(ip)
    return ip if alive else None


def scan_subnet_with_rtt(
    cidr: str,
    max_workers: int = 64,
    timeout_ms: int = 500,
) -> dict[str, float | None]:
    """Scan a subnet and return a sorted mapping of active IPv4 addresses to RTT in ms."""
    network = ipaddress.ip_network(cidr, strict=False)
    hosts = [str(host) for host in network.hosts()]
    active: dict[str, float | None] = {}

    def _probe(ip: str) -> tuple[str, bool, float | None]:
        alive, rtt = ping_host_rtt(ip, timeout_ms=timeout_ms)
        return ip, alive, rtt

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        for ip, alive, rtt in executor.map(_probe, hosts):
            if alive:
                active[ip] = rtt

    return {
        ip: active[ip]
        for ip in sorted(active, key=ipaddress.ip_address)
    }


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
