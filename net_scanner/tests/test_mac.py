from __future__ import annotations

import unittest
from unittest.mock import patch

from netlib.mac.lookup import (
    _normalize_mac,
    _parse_local_mac_from_blocks,
    lookup_arp_hostnames,
    lookup_macs,
)


class TestMacLookup(unittest.TestCase):
    def test_normalize_mac(self) -> None:
        self.assertEqual(_normalize_mac("a-b-c-1-2-3"), "0A:0B:0C:01:02:03")
        self.assertEqual(_normalize_mac("b8:27:eb:aa:bb:cc"), "B8:27:EB:AA:BB:CC")

    def test_lookup_macs_filters_subnet_and_invalid_entries(self) -> None:
        arp_lines = [
            "router.local (192.168.1.1) at 44:d9:e7:a:b:c on en0 ifscope [ethernet]",
            "? (192.168.1.2) at 00:00:00:00:00:00 on en0 ifscope [ethernet]",
            "? (192.168.1.255) at ff:ff:ff:ff:ff:ff on en0 ifscope [ethernet]",
            "? (10.0.0.5) at b8:27:eb:11:22:33 on en1 ifscope [ethernet]",
        ]
        with patch("netlib.mac.lookup._read_arp_entries", return_value=arp_lines):
            result = lookup_macs("192.168.1.0/24")
        self.assertEqual(result, {"192.168.1.1": "44:D9:E7:0A:0B:0C"})

    def test_lookup_arp_hostnames(self) -> None:
        arp_lines = [
            "gateway.lan (192.168.1.1) at 44:d9:e7:01:02:03 on en0",
            "? (192.168.1.20) at b8:27:eb:11:22:33 on en0",
            "other.lan (10.0.0.1) at dc:a6:32:11:22:33 on en1",
        ]
        with patch("netlib.mac.lookup._read_arp_entries", return_value=arp_lines):
            self.assertEqual(
                lookup_arp_hostnames("192.168.1.0/24"),
                {"192.168.1.1": "gateway.lan"},
            )

    def test_parse_local_mac_from_macos_ifconfig(self) -> None:
        output = (
            "lo0: flags=8049<UP,LOOPBACK,RUNNING,MULTICAST> mtu 16384\n"
            "\tinet 127.0.0.1 netmask 0xff000000\n"
            "en0: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500\n"
            "\tether 3c:22:fb:ab:cd:ef\n"
            "\tinet 192.168.1.50 netmask 0xffffff00 broadcast 192.168.1.255\n"
        )
        self.assertEqual(
            _parse_local_mac_from_blocks(output, "192.168.1.50"),
            "3C:22:FB:AB:CD:EF",
        )

    def test_parse_local_mac_from_linux_ip_addr(self) -> None:
        output = (
            "2: eth0: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1500\n"
            "    link/ether dc:a6:32:aa:bb:cc brd ff:ff:ff:ff:ff:ff\n"
            "    inet 10.0.0.15/24 brd 10.0.0.255 scope global eth0\n"
        )
        self.assertEqual(
            _parse_local_mac_from_blocks(output, "10.0.0.15"),
            "DC:A6:32:AA:BB:CC",
        )


if __name__ == "__main__":
    unittest.main()
