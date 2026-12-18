from __future__ import annotations

import os
import sys
from typing import Sequence, TextIO

from netlib.host import HostInfo
from netlib.ports import PortResult
from netlib.subnet import IPv6Neighbor
from netlib.vendor import PRIVATE_MAC_LABEL, is_locally_administered_mac, lookup_vendor


class Ansi:
    """ANSI escape sequences for terminal styling."""

    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    BRIGHT_BLACK = "\033[90m"
    BRIGHT_GREEN = "\033[92m"
    BRIGHT_CYAN = "\033[96m"
    BRIGHT_WHITE = "\033[97m"


def should_use_color(mode: str = "auto", stream: TextIO | None = None) -> bool:
    """Return True when ANSI colors should be emitted for stream."""
    if mode == "always":
        return True
    if mode == "never":
        return False
    if "NO_COLOR" in os.environ:
        return False
    target = stream if stream is not None else sys.stdout
    return bool(hasattr(target, "isatty") and target.isatty())


class ColorFormatter:
    """Format scan tables and status lines with optional ANSI colors."""

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled

    def style(self, text: str, *codes: str) -> str:
        """Wrap text in ANSI escape codes when color output is enabled."""
        if not self.enabled or not codes:
            return text
        return f"{''.join(codes)}{text}{Ansi.RESET}"

    def cell(self, text: str, width: int, *codes: str) -> str:
        """Pad text to width before applying ANSI color codes."""
        padded = f"{text:<{width}}"
        return self.style(padded, *codes)

    def format_ip(self, ip: str, width: int, is_local: bool = False) -> str:
        label = f"{ip} *" if is_local else ip
        if is_local:
            return self.cell(label, width, Ansi.BOLD, Ansi.BRIGHT_GREEN)
        return self.cell(label, width, Ansi.BRIGHT_CYAN)

    def format_hostname(self, hostname: str, width: int) -> str:
        if hostname == "N/A":
            return self.cell(hostname, width, Ansi.BRIGHT_BLACK)
        return self.cell(hostname, width, Ansi.BRIGHT_WHITE)

    def format_mac(self, mac: str, width: int, is_private: bool = False) -> str:
        if mac == "N/A":
            return self.cell(mac, width, Ansi.BRIGHT_BLACK)
        if is_private:
            return self.cell(mac, width, Ansi.MAGENTA)
        return self.cell(mac, width, Ansi.YELLOW)

    def format_vendor(self, vendor: str, width: int) -> str:
        if vendor == "Unknown":
            return self.cell(vendor, width, Ansi.BRIGHT_BLACK)
        if vendor == PRIVATE_MAC_LABEL:
            return self.cell(vendor, width, Ansi.MAGENTA)
        return self.cell(vendor, width, Ansi.GREEN)

    def format_rtt(self, rtt_ms: float | None, width: int) -> str:
        if rtt_ms is None:
            return self.cell("N/A", width, Ansi.BRIGHT_BLACK)
        text = f"{rtt_ms:.1f} ms"
        if rtt_ms < 10.0:
            return self.cell(text, width, Ansi.GREEN)
        if rtt_ms <= 50.0:
            return self.cell(text, width, Ansi.YELLOW)
        return self.cell(text, width, Ansi.RED)

    def format_ports(self, ports: Sequence[PortResult]) -> str:
        if not ports:
            return self.style("-", Ansi.BRIGHT_BLACK)
        parts: list[str] = []
        for item in ports:
            entry = self.style(f"{item.port}/{item.service}", Ansi.CYAN)
            if item.banner:
                entry += " " + self.style(f"({item.banner})", Ansi.DIM)
            parts.append(entry)
        return ", ".join(parts)

    def format_error(self, message: str) -> str:
        return self.style(f"Error: {message}", Ansi.BOLD, Ansi.RED)

    def format_notice(self, message: str) -> str:
        return self.style(message, Ansi.BOLD, Ansi.GREEN)

    def render_hosts_table(
        self,
        hosts: Sequence[HostInfo],
        subnet: str,
        show_ports: bool = True,
        elapsed_sec: float | None = None,
    ) -> str:
        """Render the IPv4 discovery table as a string."""
        ip_width = max(
            15,
            max((len(f"{h.ip} *" if h.is_local else h.ip) for h in hosts), default=0),
        )
        host_width = max(
            12,
            min(32, max((len(h.hostname) for h in hosts), default=0)),
        )
        mac_width = 17
        vendor_width = max(
            14,
            min(32, max((len(h.vendor) for h in hosts), default=0)),
        )
        rtt_width = 9

        lines: list[str] = [
            self.style(f"IPv4 Subnet Scan: {subnet}", Ansi.BOLD, Ansi.BRIGHT_CYAN)
        ]

        header_cells = [
            self.cell("IP Address", ip_width, Ansi.BOLD, Ansi.CYAN),
            self.cell("Hostname", host_width, Ansi.BOLD, Ansi.CYAN),
            self.cell("MAC Address", mac_width, Ansi.BOLD, Ansi.CYAN),
            self.cell("Vendor", vendor_width, Ansi.BOLD, Ansi.CYAN),
            self.cell("RTT", rtt_width, Ansi.BOLD, Ansi.CYAN),
        ]
        divider_len = ip_width + host_width + mac_width + vendor_width + rtt_width + 8
        if show_ports:
            header_cells.append(self.style("Open Ports", Ansi.BOLD, Ansi.CYAN))
            divider_len += 22

        lines.append("  ".join(header_cells))
        lines.append(self.style("-" * divider_len, Ansi.BRIGHT_BLACK))

        if not hosts:
            lines.append(self.style("No active hosts found.", Ansi.YELLOW))
        else:
            for host in hosts:
                row_cells = [
                    self.format_ip(host.ip, ip_width, is_local=host.is_local),
                    self.format_hostname(host.hostname[:host_width], host_width),
                    self.format_mac(host.mac, mac_width, is_private=host.is_private_mac),
                    self.format_vendor(host.vendor[:vendor_width], vendor_width),
                    self.format_rtt(host.rtt_ms, rtt_width),
                ]
                if show_ports:
                    row_cells.append(self.format_ports(host.ports))
                lines.append("  ".join(row_cells))

        summary = f"Active hosts: {len(hosts)}"
        if any(h.is_local for h in hosts):
            summary += "  (* local host)"
        if elapsed_sec is not None:
            summary += f"  |  Elapsed: {elapsed_sec:.2f} s"
        lines.append(self.style("-" * divider_len, Ansi.BRIGHT_BLACK))
        lines.append(self.style(summary, Ansi.BOLD, Ansi.GREEN))
        return "\n".join(lines)

    def render_ipv6_table(
        self,
        neighbors: Sequence[IPv6Neighbor],
        oui_db: dict[str, str] | None = None,
    ) -> str:
        """Render the IPv6 neighbor discovery table as a string."""
        ip_width = max(
            24,
            max((len(item.ip) for item in neighbors), default=0),
        )
        mac_width = 17
        vendors = [lookup_vendor(item.mac, oui_db) for item in neighbors]
        vendor_width = max(
            14,
            min(32, max((len(v) for v in vendors), default=0)),
        )
        iface_width = max(
            9,
            max((len(item.interface or "N/A") for item in neighbors), default=0),
        )

        lines: list[str] = [
            "",
            self.style("IPv6 Neighbors", Ansi.BOLD, Ansi.BRIGHT_CYAN),
        ]
        header_cells = [
            self.cell("IPv6 Address", ip_width, Ansi.BOLD, Ansi.CYAN),
            self.cell("MAC Address", mac_width, Ansi.BOLD, Ansi.CYAN),
            self.cell("Vendor", vendor_width, Ansi.BOLD, Ansi.CYAN),
            self.cell("Interface", iface_width, Ansi.BOLD, Ansi.CYAN),
        ]
        divider_len = ip_width + mac_width + vendor_width + iface_width + 6
        lines.append("  ".join(header_cells))
        lines.append(self.style("-" * divider_len, Ansi.BRIGHT_BLACK))

        for item, vendor in zip(neighbors, vendors):
            is_private = is_locally_administered_mac(item.mac)
            iface = item.interface or "N/A"
            row_cells = [
                self.cell(item.ip, ip_width, Ansi.BRIGHT_CYAN),
                self.format_mac(item.mac, mac_width, is_private=is_private),
                self.format_vendor(vendor[:vendor_width], vendor_width),
                self.cell(iface, iface_width, Ansi.BRIGHT_WHITE if iface != "N/A" else Ansi.BRIGHT_BLACK),
            ]
            lines.append("  ".join(row_cells))

        lines.append(self.style("-" * divider_len, Ansi.BRIGHT_BLACK))
        lines.append(self.style(f"IPv6 neighbors: {len(neighbors)}", Ansi.BOLD, Ansi.GREEN))
        return "\n".join(lines)
