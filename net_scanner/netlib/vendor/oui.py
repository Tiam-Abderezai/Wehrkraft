from __future__ import annotations
import json
from pathlib import Path
import re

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


def load_oui_file(path: str) -> dict[str, str]:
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


def lookup_vendor(mac: str, oui_db: dict[str, str] | None = None) -> str:
    """Return the vendor name for a MAC address."""
    prefix = _extract_prefix(mac)
    db = oui_db if oui_db is not None else BUILTIN_OUI
    return db.get(prefix, "Unknown")
