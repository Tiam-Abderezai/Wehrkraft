from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from netlib.vendor.oui import (
    PRIVATE_MAC_LABEL,
    _extract_prefix,
    is_locally_administered_mac,
    load_default_oui_db,
    load_oui_file,
    lookup_vendor,
    update_oui_cache,
)


class TestVendorLookup(unittest.TestCase):
    def test_extract_prefix(self) -> None:
        self.assertEqual(_extract_prefix("b8-27-eb-11-22-33"), "B8:27:EB")
        self.assertEqual(_extract_prefix("bad"), "")

    def test_is_locally_administered_mac(self) -> None:
        # 0x02 bit set, 0x01 bit clear -> locally administered unicast
        self.assertTrue(is_locally_administered_mac("02:11:22:33:44:55"))
        self.assertTrue(is_locally_administered_mac("DA:A1:19:00:11:22"))
        # Universal unicast
        self.assertFalse(is_locally_administered_mac("B8:27:EB:11:22:33"))
        # Multicast (0x01 set)
        self.assertFalse(is_locally_administered_mac("03:11:22:33:44:55"))

    def test_lookup_vendor_builtin_private_and_unknown(self) -> None:
        self.assertEqual(lookup_vendor("B8:27:EB:01:02:03"), "Raspberry Pi Foundation")
        self.assertEqual(lookup_vendor("02:AA:BB:CC:DD:EE"), PRIVATE_MAC_LABEL)
        self.assertEqual(lookup_vendor("00:DE:AD:BE:EF:00"), "Unknown")

    def test_load_oui_txt_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            oui_txt = Path(tmpdir) / "oui.txt"
            oui_txt.write_text(
                "AA-BB-CC   (hex)\tExample Corp\n",
                encoding="utf-8",
            )
            db = load_oui_file(oui_txt)
            self.assertEqual(lookup_vendor("AA:BB:CC:11:22:33", db), "Example Corp")

    def test_load_oui_json_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            oui_json = Path(tmpdir) / "oui.json"
            oui_json.write_text(
                json.dumps({"11:22:33": "JSON Vendor Inc."}),
                encoding="utf-8",
            )
            db = load_oui_file(oui_json)
            self.assertEqual(lookup_vendor("11:22:33:44:55:66", db), "JSON Vendor Inc.")

    def test_load_default_oui_db_prefers_cache_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = Path(tmpdir) / "oui.txt"
            cache_path.write_text("CC-DD-EE   (hex)\tCached Maker\n", encoding="utf-8")
            db = load_default_oui_db(oui_file=None, cache_path=cache_path)
            self.assertEqual(lookup_vendor("CC:DD:EE:00:00:01", db), "Cached Maker")

    def test_update_oui_cache_writes_downloaded_content(self) -> None:
        sample_bytes = b"12-34-56   (hex)\tDownloaded Co.\n"
        mock_response = MagicMock()
        mock_response.read.return_value = sample_bytes
        mock_response.__enter__.return_value = mock_response

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = Path(tmpdir) / "nested" / "oui.txt"
            with patch("netlib.vendor.oui.urlopen", return_value=mock_response):
                saved = update_oui_cache(cache_path=cache_path)
            self.assertEqual(saved, cache_path)
            self.assertEqual(cache_path.read_text(encoding="utf-8"), sample_bytes.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
