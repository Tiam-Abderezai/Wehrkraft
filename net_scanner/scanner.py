import argparse
from netlib.mac import lookup_macs
from netlib.subnet import get_local_subnet, scan_subnet
from netlib.vendor import load_oui_file, lookup_vendor


def parse_args() -> argparse.Namespace:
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
    return parser.parse_args()


def main() -> None:
    """Run the subnet, MAC, and vendor scan."""
    args = parse_args()
    subnet = args.subnet or get_local_subnet()
    oui_db = load_oui_file(args.oui_file) if args.oui_file else None

    active_ips = scan_subnet(subnet)
    mac_map = lookup_macs(subnet)

    print(f"{'IP Address':<16} {'MAC Address':<18} {'Vendor'}")
    print("-" * 60)

    for ip in active_ips:
        mac = mac_map.get(ip, "N/A")
        vendor = lookup_vendor(mac, oui_db) if mac != "N/A" else "Unknown"
        print(f"{ip:<16} {mac:<18} {vendor}")


if __name__ == "__main__":
    main()
