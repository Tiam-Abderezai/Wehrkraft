from __future__ import annotations

import json
from pathlib import Path
import re
from urllib.request import Request, urlopen

IEEE_OUI_URL = "https://standards-oui.ieee.org/oui/oui.txt"
DEFAULT_OUI_CACHE = Path.home() / ".cache" / "net_scanner" / "oui.txt"
PRIVATE_MAC_LABEL = "Private / Randomized"

BUILTIN_OUI: dict[str, str] = {
    "00:03:93": "Apple, Inc.",
    "00:0C:29": "VMware, Inc.",
    "00:14:22": "Dell Inc.",
    "00:1A:11": "Google, Inc.",
    "00:1B:21": "Intel Corporate",
    "00:50:56": "VMware, Inc.",
    "08:00:27": "Oracle VirtualBox",
    "18:FE:34": "Espressif Inc.",
    "24:0A:C4": "Espressif Inc.",
    "3C:22:FB": "Apple, Inc.",
    "44:D9:E7": "Ubiquiti Inc.",
    "50:C7:BF": "TP-Link Technologies",
    "B8:27:EB": "Raspberry Pi Foundation",
    "DC:A6:32": "Raspberry Pi Trading Ltd",
    "E4:5F:01": "Raspberry Pi Trading Ltd",
    "F0:9F:C2": "Ubiquiti Inc.",
}

OUI_LINE_PATTERN = re.compile(
    r"^([0-9A-Fa-f]{2}[:-][0-9A-Fa-f]{2}[:-][0-9A-Fa-f]{2})\s+\(hex\)\s+(.+)$"
)


def _extract_prefix(mac: str) -> str:
    """Return the uppercase OUI prefix (XX:XX:XX) from a MAC address."""
    cleaned = re.sub(r"[^0-9A-Fa-f]", "", mac).upper()
    if len(cleaned) < 6:
        return ""
    return f"{cleaned[0:2]}:{cleaned[2:4]}:{cleaned[4:6]}"


def is_locally_administered_mac(mac: str) -> bool:
    """Return True if the MAC address has the locally administered unicast bit set."""
    cleaned = re.sub(r"[^0-9A-Fa-f]", "", mac)
    if len(cleaned) < 2:
        return False
    first_octet = int(cleaned[0:2], 16)
    return bool(first_octet & 0x02) and not bool(first_octet & 0x01)


def load_oui_file(path: str | Path) -> dict[str, str]:
    """Load an IEEE oui.txt or JSON file into an OUI mapping."""
    db = dict(BUILTIN_OUI)
    file_path = Path(path)

    if file_path.suffix.lower() == ".json":
        raw = json.loads(file_path.read_text(encoding="utf-8"))
        for key, vendor in raw.items():
            prefix = _extract_prefix(key)
            if prefix:
                db[prefix] = str(vendor).strip()
        return db

    for line in file_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        match = OUI_LINE_PATTERN.match(line.strip())
        if match:
            prefix = _extract_prefix(match.group(1))
            db[prefix] = match.group(2).strip()

    return db


def update_oui_cache(
    url: str = IEEE_OUI_URL,
    cache_path: Path = DEFAULT_OUI_CACHE,
    timeout: float = 15.0,
) -> Path:
    """Download the IEEE OUI database and store it in cache_path."""
    request = Request(url, headers={"User-Agent": "net_scanner/1.0"})
    with urlopen(request, timeout=timeout) as response:
        content = response.read().decode("utf-8", errors="ignore")

    cache_path = Path(cache_path)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(content, encoding="utf-8")
    return cache_path


def load_default_oui_db(
    oui_file: str | None = None,
    cache_path: Path = DEFAULT_OUI_CACHE,
) -> dict[str, str]:
    """Load the OUI database from oui_file, local cache, or built-in entries."""
    if oui_file:
        return load_oui_file(oui_file)
    if Path(cache_path).exists():
        return load_oui_file(cache_path)
    return dict(BUILTIN_OUI)


def lookup_vendor(mac: str, oui_db: dict[str, str] | None = None) -> str:
    """Return the vendor name for a MAC address."""
    prefix = _extract_prefix(mac)
    db = oui_db if oui_db is not None else BUILTIN_OUI
    vendor = db.get(prefix)
    if vendor:
        return vendor
    if is_locally_administered_mac(mac):
        return PRIVATE_MAC_LABEL
    return "Unknown"
