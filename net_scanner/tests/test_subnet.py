from __future__ import annotations

import unittest
from unittest.mock import patch

from netlib.subnet.discover import (
    _parse_ifconfig_prefix,
    _parse_ip_addr_prefix,
    _parse_ipconfig_prefix,
    _parse_ping_rtt,
    get_local_subnet,
    scan_subnet,
    scan_subnet_with_rtt,
)
from netlib.subnet.ipv6 import IPv6Neighbor, _parse_ipv6_neighbors


class TestSubnetDiscovery(unittest.TestCase):
    def test_parse_ifconfig_hex_netmask(self) -> None:
        sample = (
            "en0: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500\n"
            "\tether 3c:22:fb:11:22:33\n"
            "\tinet 192.168.10.42 netmask 0xfffffc00 broadcast 192.168.11.255\n"
        )
        self.assertEqual(_parse_ifconfig_prefix(sample, "192.168.10.42"), 22)

    def test_parse_ip_addr_prefix(self) -> None:
        sample = "2: eth0    inet 10.20.30.40/23 brd 10.20.31.255 scope global eth0\n"
        self.assertEqual(_parse_ip_addr_prefix(sample, "10.20.30.40"), 23)

    def test_parse_ipconfig_prefix(self) -> None:
        sample = (
            "Ethernet adapter Ethernet:\n"
            "   IPv4 Address. . . . . . . . . . . : 172.16.5.9\n"
            "   Subnet Mask . . . . . . . . . . . : 255.255.0.0\n"
        )
        self.assertEqual(_parse_ipconfig_prefix(sample, "172.16.5.9"), 16)

    def test_get_local_subnet_uses_detected_prefix(self) -> None:
        with patch("netlib.subnet.discover.get_local_ip", return_value="10.0.5.12"), patch(
            "netlib.subnet.discover._detect_prefix_length", return_value=22
        ):
            self.assertEqual(get_local_subnet(), "10.0.4.0/22")

    def test_get_local_subnet_falls_back_to_24(self) -> None:
        with patch("netlib.subnet.discover.get_local_ip", return_value="192.168.1.55"), patch(
            "netlib.subnet.discover._detect_prefix_length", return_value=None
        ):
            self.assertEqual(get_local_subnet(), "192.168.1.0/24")

    def test_get_local_subnet_respects_explicit_prefix(self) -> None:
        with patch("netlib.subnet.discover.get_local_ip", return_value="192.168.1.55"):
            self.assertEqual(get_local_subnet(prefix=28), "192.168.1.48/28")

    def test_parse_ping_rtt_formats(self) -> None:
        self.assertAlmostEqual(
            _parse_ping_rtt("64 bytes from 192.168.1.1: icmp_seq=0 ttl=64 time=2.456 ms"),
            2.456,
        )
        self.assertAlmostEqual(
            _parse_ping_rtt("Reply from 192.168.1.1: bytes=32 time<1ms TTL=64"),
            1.0,
        )
        self.assertIsNone(_parse_ping_rtt("Request timeout for icmp_seq 0"))

    def test_scan_subnet_returns_sorted_active_ips(self) -> None:
        alive_set = {"192.168.1.10", "192.168.1.2"}

        def fake_ping(ip: str) -> str | None:
            return ip if ip in alive_set else None

        with patch("netlib.subnet.discover._ping_host", side_effect=fake_ping):
            self.assertEqual(
                scan_subnet("192.168.1.0/28", max_workers=4),
                ["192.168.1.2", "192.168.1.10"],
            )

    def test_scan_subnet_with_rtt(self) -> None:
        responses = {
            "192.168.1.1": (True, 1.5),
            "192.168.1.12": (True, 14.2),
        }

        def fake_ping_rtt(ip: str, timeout_ms: int = 500) -> tuple[bool, float | None]:
            return responses.get(ip, (False, None))

        with patch("netlib.subnet.discover.ping_host_rtt", side_effect=fake_ping_rtt):
            result = scan_subnet_with_rtt("192.168.1.0/28", max_workers=4)
            self.assertEqual(list(result.keys()), ["192.168.1.1", "192.168.1.12"])
            self.assertAlmostEqual(result["192.168.1.1"], 1.5)
            self.assertAlmostEqual(result["192.168.1.12"], 14.2)


class TestIPv6Discovery(unittest.TestCase):
    def test_parse_macos_ndp_output(self) -> None:
        lines = [
            "Neighbor                             Linklayer Address  Netif Expire    S Flags",
            "fe80::1%en0                          44:d9:e7:1:2:3       en0 23h59m    R R",
            "fe80::2%en0                          (incomplete)         en0 expired   I",
            "ff02::1%en0                          33:33:0:0:0:1        en0 permanent R",
            "::1                                  00:00:00:00:00:00    lo0 permanent R",
        ]
        result = _parse_ipv6_neighbors(lines)
        self.assertEqual(
            result,
            [IPv6Neighbor(ip="fe80::1", mac="44:D9:E7:01:02:03", interface="en0")],
        )

    def test_parse_linux_ip_neigh_output(self) -> None:
        lines = [
            "fe80::a00:27ff:fe4e:66a1 dev eth0 lladdr 08:00:27:4e:66:a1 router REACHABLE",
            "2001:db8::10 dev eth0 lladdr b8:27:eb:aa:bb:cc STALE",
        ]
        result = _parse_ipv6_neighbors(lines)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0].ip, "2001:db8::10")
        self.assertEqual(result[0].mac, "B8:27:EB:AA:BB:CC")
        self.assertEqual(result[0].interface, "eth0")

    def test_parse_windows_netsh_output(self) -> None:
        lines = [
            "Interface 12: Wi-Fi",
            "Internet Address                              Physical Address   Type",
            "fe80::1                                       dc-a6-32-11-22-33  Reachable",
        ]
        result = _parse_ipv6_neighbors(lines)
        self.assertEqual(
            result,
            [IPv6Neighbor(ip="fe80::1", mac="DC:A6:32:11:22:33", interface="Wi-Fi")],
        )


if __name__ == "__main__":
    unittest.main()
