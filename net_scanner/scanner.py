from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import ipaddress
import sys
import time
from typing import Sequence

from netlib.display import ColorFormatter, should_use_color
from netlib.host import HostInfo, lookup_hostnames
from netlib.mac import get_local_mac, lookup_arp_hostnames, lookup_macs
from netlib.ports import COMMON_PORTS, PortResult, scan_ports
from netlib.subnet import (
    discover_ipv6_neighbors,
    get_local_ip,
    get_local_subnet,
    scan_subnet_with_rtt,
)
from netlib.vendor import (
    is_locally_administered_mac,
    load_default_oui_db,
    lookup_vendor,
    update_oui_cache,
)


def parse_ports(raw: str) -> list[int]:
    """Parse a comma-separated list of TCP port numbers."""
    ports: list[int] = []
    for token in raw.split(","):
        cleaned = token.strip()
        if not cleaned:
            continue
        try:
            port = int(cleaned)
        except ValueError as exc:
            raise ValueError(f"Invalid port number: {cleaned}") from exc
        if not 1 <= port <= 65535:
            raise ValueError(f"Port out of range (1-65535): {port}")
        if port not in ports:
            ports.append(port)
    if not ports:
        raise ValueError("No valid ports provided.")
    return sorted(ports)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Scan a local subnet.")
    parser.add_argument(
        "-s",
        "--subnet",
        help="Target subnet in CIDR format (example: 192.168.1.0/24).",
    )
    parser.add_argument(
        "-o",
        "--oui-file",
        help="Path to an optional IEEE oui.txt or JSON file.",
    )
    parser.add_argument(
        "--update-oui",
        action="store_true",
        help="Download the IEEE oui.txt database to the local cache before exit.",
    )
    parser.add_argument(
        "-p",
        "--ports",
        help="Comma-separated TCP ports to scan (default: common ports).",
    )
    parser.add_argument(
        "--no-ports",
        action="store_true",
        help="Skip TCP port scanning.",
    )
    parser.add_argument(
        "--no-ipv6",
        action="store_true",
        help="Skip IPv6 neighbor discovery.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=64,
        help="Maximum worker threads for subnet scanning (default: 64).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=500,
        help="Ping timeout in milliseconds (default: 500).",
    )
    parser.add_argument(
        "--color",
        choices=("auto", "always", "never"),
        default="auto",
        help="Color output mode (default: auto).",
    )
    return parser.parse_args(argv)


def collect_hosts(
    subnet: str,
    oui_db: dict[str, str],
    ports: Sequence[int] | None = COMMON_PORTS,
    max_workers: int = 64,
    timeout_ms: int = 500,
) -> list[HostInfo]:
    """Discover IPv4 hosts on subnet and enrich each host with metadata."""
    network = ipaddress.ip_network(subnet, strict=False)
    rtt_map = scan_subnet_with_rtt(subnet, max_workers=max_workers, timeout_ms=timeout_ms)
    mac_map = lookup_macs(subnet)
    arp_hostnames = lookup_arp_hostnames(subnet)

    local_ip: str | None = None
    try:
        candidate_local = get_local_ip()
        if ipaddress.ip_address(candidate_local) in network:
            local_ip = candidate_local
            if local_ip not in mac_map:
                local_mac = get_local_mac(local_ip)
                if local_mac:
                    mac_map[local_ip] = local_mac
    except OSError:
        local_ip = None

    all_ips = set(rtt_map) | set(mac_map)
    if local_ip:
        all_ips.add(local_ip)

    sorted_ips = sorted(all_ips, key=ipaddress.ip_address)
    hostnames = lookup_hostnames(sorted_ips, arp_hostnames=arp_hostnames)

    port_map: dict[str, list[PortResult]] = {}
    if ports and sorted_ips:
        host_workers = max(1, min(16, len(sorted_ips)))
        with ThreadPoolExecutor(max_workers=host_workers) as executor:
            futures = {
                ip: executor.submit(scan_ports, ip, ports)
                for ip in sorted_ips
            }
            for ip, future in futures.items():
                port_map[ip] = future.result()

    hosts: list[HostInfo] = []
    for ip in sorted_ips:
        mac = mac_map.get(ip, "N/A")
        is_private = is_locally_administered_mac(mac) if mac != "N/A" else False
        vendor = lookup_vendor(mac, oui_db) if mac != "N/A" else "Unknown"
        is_local = ip == local_ip
        if is_local:
            source = "local"
        elif ip in rtt_map:
            source = "icmp"
        else:
            source = "arp"

        hosts.append(
            HostInfo(
                ip=ip,
                hostname=hostnames.get(ip, "N/A"),
                mac=mac,
                vendor=vendor,
                rtt_ms=rtt_map.get(ip),
                ports=tuple(port_map.get(ip, ())),
                is_local=is_local,
                is_private_mac=is_private,
                discovery_source=source,
            )
        )

    return hosts


def main(argv: list[str] | None = None) -> int:
    """Run the network discovery, host information, and color CLI display."""
    args = parse_args(argv)
    formatter = ColorFormatter(enabled=should_use_color(args.color))

    if args.update_oui:
        try:
            cache_path = update_oui_cache()
        except OSError as exc:
            print(formatter.format_error(f"Failed to update OUI cache: {exc}"), file=sys.stderr)
            return 1
        print(formatter.format_notice(f"Updated OUI cache at {cache_path}"))
        return 0

    try:
        subnet = args.subnet or get_local_subnet()
        ipaddress.ip_network(subnet, strict=False)
    except (OSError, ValueError) as exc:
        print(formatter.format_error(f"Invalid subnet: {exc}"), file=sys.stderr)
        return 1

    try:
        oui_db = load_default_oui_db(args.oui_file)
    except (OSError, ValueError) as exc:
        print(formatter.format_error(f"Failed to load OUI database: {exc}"), file=sys.stderr)
        return 1

    scan_port_list: Sequence[int] | None
    if args.no_ports:
        scan_port_list = None
    elif args.ports:
        try:
            scan_port_list = parse_ports(args.ports)
        except ValueError as exc:
            print(formatter.format_error(str(exc)), file=sys.stderr)
            return 1
    else:
        scan_port_list = COMMON_PORTS

    start = time.monotonic()
    hosts = collect_hosts(
        subnet=subnet,
        oui_db=oui_db,
        ports=scan_port_list,
        max_workers=max(1, args.workers),
        timeout_ms=max(100, args.timeout),
    )
    elapsed = time.monotonic() - start

    print(
        formatter.render_hosts_table(
            hosts=hosts,
            subnet=subnet,
            show_ports=not args.no_ports,
            elapsed_sec=elapsed,
        )
    )

    if not args.no_ipv6:
        neighbors = discover_ipv6_neighbors()
        if neighbors:
            print(formatter.render_ipv6_table(neighbors=neighbors, oui_db=oui_db))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
