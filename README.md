# wehrkraft

An interactive, zero-dependency Python CLI launcher (`wehrkraft`) that automatically discovers and runs Python scripts in the repository as commands, bundled with a local network scanner (`net_scanner`).

## Requirements

- **Python 3.9+** (standard library only; no third-party packages required)
- **For `net_scanner`**: standard OS networking utilities (`ping`, and `arp` / `ip` / `ifconfig` / `ndp` / `ipconfig` / `netsh` depending on platform)

## Installation

Install in editable mode from the repository root so newly added Python scripts are discovered automatically:

```bash
pip install -e .
```

*(On older `setuptools < 64` environments such as macOS system Python 3.9, run `python3 setup.py develop --user --no-deps` and ensure the installed `wehrkraft` binary directory is on your `PATH`.)*

You can also run Wehrkraft without installing it:

```bash
python3 -m wehrkraft
```

## Wehrkraft CLI

### Interactive Mode

Launch the interactive shell from anywhere:

```bash
wehrkraft
```

This displays the **Wehrkraft** startup screen (`Enter "?" for more options`) and opens the `wehrkraft>` prompt with tab completion (`readline` / `libedit`) for built-in and discovered script commands.

#### Built-in Shell Commands

| Command | Description |
| --- | --- |
| `?`, `help` | List all discovered Python scripts, their descriptions, and script paths. |
| `? <command>`, `help <command>` | Run `<command> --help` to display a script's usage help. |
| `<command> [args...]` | Run a discovered script by command name or relative path (e.g., `scanner --no-ports` or `net_scanner/scanner -s 192.168.1.0/24`). |
| `reload`, `refresh` | Re-scan the repository to pick up newly added or updated scripts. |
| `clear` | Clear the terminal and redraw the welcome screen. |
| `exit`, `quit` | Exit Wehrkraft. |

### Direct Invocation

Run discovery or invoke any discovered script directly from your shell without entering interactive mode:

```bash
wehrkraft --list                      # List all discovered script commands
wehrkraft ?                           # Alias for --list
wehrkraft scanner --help              # Forward arguments to a discovered script
wehrkraft scanner --no-ports          # Run the network scanner directly
wehrkraft --root /path/to/repo --list # Scan a custom directory
```

### CLI Options

| Option | Default | Description |
| --- | --- | --- |
| `--color {auto,always,never}` | `auto` | Control ANSI color output (`NO_COLOR` disables `auto`). |
| `--root PATH` | Repo root / `WEHRKRAFT_ROOT` | Root directory to scan for runnable Python scripts. |
| `--no-clear` | `false` | Do not clear the terminal when starting the interactive screen. |
| `--list` | `false` | List all discovered script commands and exit. |
| `-v`, `--version` | — | Print the `wehrkraft` version and exit. |

**Environment variables:**
- `WEHRKRAFT_ROOT`: Overrides the default script discovery root when `--root` is not provided.
- `NO_COLOR`: Disables ANSI colors when `--color` is `auto`.

### Automatic Script Discovery

Wehrkraft discovers runnable scripts using safe AST inspection (files are parsed, never imported or executed during discovery):

- **What gets discovered**: Any `.py` file containing an `if __name__ == "__main__":` guard or a Python shebang (`#!...python`).
- **Command naming**: Uses the filename stem by default (e.g., `net_scanner/scanner.py` → `scanner`). Generic stems (`app`, `cli`, `main`, `run`) take their parent directory name. If two scripts produce the same command name, both fall back to their relative path without `.py`.
- **Descriptions**: Extracted automatically from (1) the module docstring's first line, (2) an `argparse.ArgumentParser(description=...)` string literal, (3) `def main()`'s docstring, or (4) a `Run <relative_path>` fallback.
- **Exclusions**: Hidden files/directories (`.`-prefixed), `wehrkraft/`, `tests/`, `test/`, `__pycache__/`, `venv/`, `env/`, `build/`, `dist/`, `node_modules/`, `*.egg-info/`, `setup.py`, `conftest.py`, `__init__.py`, `__main__.py`, `test_*.py`, and `*_test.py`.

## Bundled Tool: Network Scanner (`net_scanner`)

### Features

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

### Usage

Run the scanner via `wehrkraft scanner` (or `scanner` inside the interactive prompt), or directly with `python3 net_scanner/scanner.py`:

```bash
# Scan the auto-detected local subnet (with color output always enabled)
wehrkraft scanner --color always

# Scan a specific CIDR subnet
wehrkraft scanner -s 192.168.1.0/24

# Scan specific TCP ports
wehrkraft scanner -p 22,80,443,8080

# Fast host-only scan (skip port scanning and IPv6 neighbor discovery)
wehrkraft scanner --no-ports --no-ipv6

# Download/update the full IEEE OUI vendor database to ~/.cache/net_scanner/oui.txt
wehrkraft scanner --update-oui

# Use a custom OUI database file (.txt or .json)
wehrkraft scanner -o /path/to/oui.txt

# Or invoke the script directly without the launcher
python3 net_scanner/scanner.py --no-ports
```

### Scanner CLI Options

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
.
├── pyproject.toml           # PEP 621 package metadata and console entry point
├── setup.py                 # Setuptools compatibility shim
├── wehrkraft/
│   ├── __init__.py          # Package version
│   ├── __main__.py          # `python3 -m wehrkraft` entry point
│   ├── cli.py               # Interactive shell and direct CLI dispatcher
│   ├── discovery.py         # AST-based discovery of runnable Python scripts
│   └── screen.py            # ANSI welcome screen and `?` options menu
├── net_scanner/
│   ├── scanner.py           # Network scanner CLI entry point and orchestration
│   ├── netlib/
│   │   ├── display.py       # ANSI color formatting and table rendering
│   │   ├── host/info.py     # HostInfo dataclass and concurrent hostname resolution
│   │   ├── mac/lookup.py    # ARP table and local interface MAC lookups
│   │   ├── ports/scan.py    # Concurrent TCP port scanner and banner grabber
│   │   ├── subnet/
│   │   │   ├── discover.py  # Local subnet detection and ICMP ping sweep
│   │   │   └── ipv6.py      # OS IPv6 neighbor table discovery
│   │   └── vendor/oui.py    # OUI database loading, caching, and vendor lookup
│   └── tests/               # Network scanner unit tests
└── tests/
    └── test_wehrkraft_cli.py # Unit tests for CLI launcher and script discovery
```

## Running Tests

```bash
# Wehrkraft CLI and script discovery tests
python3 -m unittest discover -s tests -t . -v

# Network scanner tests
python3 -m unittest discover -s net_scanner/tests -t net_scanner -v
```
