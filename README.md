# wehrkraft

A zero-dependency Python network scanner (`net_scanner`) for discovering IPv4 hosts, IPv6 neighbors, MAC addresses, vendors, hostnames, latency, and open TCP ports on a local network.

## Features

- **Automatic Subnet Detection**: Detects the local IPv4 address and CIDR prefix from OS interface configuration (`ifconfig`, `ip addr`, or `ipconfig`), falling back to `/24`.
- **IPv4 Host Discovery**: Performs concurrent ICMP ping sweeps with round-trip time (RTT) measurement and merges results with the OS ARP table and local host.
- **MAC & Vendor Identification**:
  - Reads MAC addresses from `/proc/net/arp`, `arp -a`, or `ip neigh`, plus the local interface.
  - Resolves vendors via a built-in OUI table, a locally cached IEEE `oui.txt` (`~/.cache/net_scanner/oui.txt`), or a custom IEEE `oui.txt` / JSON file.
  - Flags locally administered (randomized) MAC addresses as `Private / Randomized`.
- **Hostname Resolution**: Concurrently resolves hostnames via reverse DNS with fallback to ARP hostnames.
- **TCP Port Scanning & Banner Grabbing**: Concurrently scans common or custom TCP ports, maps service names, and reads basic service banners (including HTTP `Server:` headers).
- **IPv6 Neighbor Discovery**: Reads the OS IPv6 neighbor cache (`ndp -an` on macOS, `ip -6 neigh show` on Linux, `netsh interface ipv6 show neighbors` on Windows).
- **Colorized CLI Output**: Renders formatted tables with ANSI colors, automatically respecting TTY detection and the `NO_COLOR` environment variable.

## Requirements

- Python 3.9+ (uses only the Python standard library; no third-party packages required)
- Standard OS networking utilities (`ping`, and `arp` / `ip` / `ifconfig` / `ndp` / `ipconfig` / `netsh` depending on platform)

## Usage

Run the scanner from the repository root:

```bash
# Scan the auto-detected local subnet (with color output always enabled)
python3 net_scanner/scanner.py --color always

# Scan a specific CIDR subnet
python3 net_scanner/scanner.py -s 192.168.1.0/24

# Scan specific TCP ports
python3 net_scanner/scanner.py -p 22,80,443,8080

# Fast host-only scan (skip port scanning and IPv6 neighbor discovery)
python3 net_scanner/scanner.py --no-ports --no-ipv6

# Download/update the full IEEE OUI vendor database to ~/.cache/net_scanner/oui.txt
python3 net_scanner/scanner.py --update-oui

# Use a custom OUI database file (.txt or .json)
python3 net_scanner/scanner.py -o /path/to/oui.txt
```

### CLI Options

| Option | Default | Description |
| --- | --- | --- |
| `-s`, `--subnet CIDR` | Auto-detected | Target IPv4 subnet in CIDR notation (e.g., `192.168.1.0/24`). |
| `-o`, `--oui-file PATH` | Cache / built-in | Path to an IEEE `oui.txt` or JSON OUI vendor mapping file. |
| `--update-oui` | `false` | Download the IEEE `oui.txt` database to `~/.cache/net_scanner/oui.txt` and exit. |
| `-p`, `--ports PORTS` | Common ports | Comma-separated TCP ports to scan (1–65535). |
| `--no-ports` | `false` | Skip TCP port scanning. |
| `--no-ipv6` | `false` | Skip IPv6 neighbor discovery. |
| `--workers N` | `64` | Maximum worker threads for subnet scanning. |
| `--timeout MS` | `500` | Ping timeout in milliseconds. |
| `--color {auto,always,never}` | `auto` | Control ANSI color output (`NO_COLOR` disables `auto`). |

### Default Scanned Ports

When `-p` / `--ports` and `--no-ports` are not specified, the scanner checks:

`21` (ftp), `22` (ssh), `23` (telnet), `25` (smtp), `53` (dns), `80` (http), `110` (pop3), `143` (imap), `443` (https), `445` (smb), `548` (afp), `631` (ipp), `3306` (mysql), `3389` (rdp), `5432` (postgres), `6379` (redis), `8000` (http-alt), `8080` (http-proxy), `8443` (https-alt).

## Project Structure

```text
net_scanner/
├── scanner.py               # CLI entry point and orchestration
├── netlib/
│   ├── display.py           # ANSI color formatting and table rendering
│   ├── host/info.py         # HostInfo dataclass and concurrent hostname resolution
│   ├── mac/lookup.py        # ARP table and local interface MAC lookups
│   ├── ports/scan.py        # Concurrent TCP port scanner and banner grabber
│   ├── subnet/
│   │   ├── discover.py      # Local subnet detection and ICMP ping sweep
│   │   └── ipv6.py          # OS IPv6 neighbor table discovery
│   └── vendor/oui.py        # OUI database loading, caching, and vendor lookup
└── tests/                   # Unit tests
```

## Running Tests

```bash
python3 -m unittest discover -s net_scanner/tests -t net_scanner -v
```
