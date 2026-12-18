from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import socket
from typing import Sequence

COMMON_PORTS: tuple[int, ...] = (
    21,
    22,
    23,
    25,
    53,
    80,
    110,
    143,
    443,
    445,
    548,
    631,
    3306,
    3389,
    5432,
    6379,
    8000,
    8080,
    8443,
)

SERVICE_NAMES: dict[int, str] = {
    21: "ftp",
    22: "ssh",
    23: "telnet",
    25: "smtp",
    53: "dns",
    80: "http",
    110: "pop3",
    143: "imap",
    443: "https",
    445: "smb",
    548: "afp",
    631: "ipp",
    3306: "mysql",
    3389: "rdp",
    5432: "postgres",
    6379: "redis",
    8000: "http-alt",
    8080: "http-proxy",
    8443: "https-alt",
}

HTTP_PORTS = {80, 8000, 8080}
TLS_PORTS = {443, 8443}


@dataclass(frozen=True)
class PortResult:
    """One open TCP port and its optional service banner."""

    port: int
    service: str
    banner: str = ""


def get_service_name(port: int) -> str:
    """Return a short service name for a TCP port."""
    if port in SERVICE_NAMES:
        return SERVICE_NAMES[port]
    try:
        return socket.getservbyport(port, "tcp")
    except OSError:
        return "unknown"


def _clean_banner(raw: bytes, max_length: int = 60) -> str:
    """Convert raw banner bytes into a printable single-line string."""
    text = raw.decode("utf-8", errors="ignore")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return ""
    for line in lines:
        if line.lower().startswith("server:"):
            server_val = line.split(":", 1)[1].strip()
            if server_val:
                return _truncate_printable(server_val, max_length)
    return _truncate_printable(lines[0], max_length)


def _truncate_printable(text: str, max_length: int) -> str:
    """Keep printable ASCII characters and trim to max_length."""
    cleaned = "".join(ch for ch in text if 32 <= ord(ch) <= 126).strip()
    if len(cleaned) <= max_length:
        return cleaned
    return cleaned[: max_length - 3] + "..."


def _read_banner(sock: socket.socket, ip: str, port: int, timeout: float) -> str:
    """Read a simple service banner from an open TCP socket."""
    if port in TLS_PORTS:
        return ""
    sock.settimeout(min(timeout, 0.5))
    try:
        if port in HTTP_PORTS:
            request = f"HEAD / HTTP/1.0\r\nHost: {ip}\r\nConnection: close\r\n\r\n"
            sock.sendall(request.encode("ascii"))
        data = sock.recv(512)
    except OSError:
        return ""
    return _clean_banner(data)


def scan_port(
    ip: str,
    port: int,
    timeout: float = 0.35,
    read_banner: bool = True,
) -> PortResult | None:
    """Test one TCP port on ip. Return PortResult if the port is open."""
    try:
        with socket.create_connection((ip, port), timeout=timeout) as sock:
            banner = _read_banner(sock, ip, port, timeout) if read_banner else ""
            return PortResult(port=port, service=get_service_name(port), banner=banner)
    except OSError:
        return None


def scan_ports(
    ip: str,
    ports: Sequence[int] = COMMON_PORTS,
    timeout: float = 0.35,
    max_workers: int = 32,
    read_banner: bool = True,
) -> list[PortResult]:
    """Scan TCP ports on ip and return open ports sorted by port number."""
    if not ports:
        return []

    worker_count = max(1, min(max_workers, len(ports)))
    results: list[PortResult] = []

    def _probe(port: int) -> PortResult | None:
        return scan_port(ip, port, timeout=timeout, read_banner=read_banner)

    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        for res in executor.map(_probe, ports):
            if res is not None:
                results.append(res)

    return sorted(results, key=lambda item: item.port)
