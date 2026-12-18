from __future__ import annotations

import io
import os
import unittest
from unittest.mock import patch

from netlib.display import Ansi, ColorFormatter, should_use_color
from netlib.host import HostInfo
from netlib.ports import PortResult
from netlib.subnet import IPv6Neighbor
from netlib.vendor import PRIVATE_MAC_LABEL
import scanner


class _FakeTty(io.StringIO):
    def __init__(self, is_tty: bool) -> None:
        super().__init__()
        self._is_tty = is_tty

    def isatty(self) -> bool:
        return self._is_tty


class TestColorFormatter(unittest.TestCase):
    def test_should_use_color_modes(self) -> None:
        self.assertTrue(should_use_color("always", stream=_FakeTty(False)))
        self.assertFalse(should_use_color("never", stream=_FakeTty(True)))
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("NO_COLOR", None)
            self.assertTrue(should_use_color("auto", stream=_FakeTty(True)))
            self.assertFalse(should_use_color("auto", stream=_FakeTty(False)))
        with patch.dict(os.environ, {"NO_COLOR": "1"}):
            self.assertFalse(should_use_color("auto", stream=_FakeTty(True)))

    def test_rtt_color_thresholds(self) -> None:
        fmt = ColorFormatter(enabled=True)
        self.assertIn(Ansi.GREEN, fmt.format_rtt(2.5, 9))
        self.assertIn(Ansi.YELLOW, fmt.format_rtt(25.0, 9))
        self.assertIn(Ansi.RED, fmt.format_rtt(120.0, 9))
        self.assertIn(Ansi.BRIGHT_BLACK, fmt.format_rtt(None, 9))

    def test_render_hosts_table_with_and_without_color(self) -> None:
        hosts = [
            HostInfo(
                ip="192.168.1.1",
                hostname="router.local",
                mac="44:D9:E7:01:02:03",
                vendor="Ubiquiti Inc.",
                rtt_ms=1.8,
                ports=(PortResult(80, "http", "nginx"),),
                is_local=False,
                is_private_mac=False,
            ),
            HostInfo(
                ip="192.168.1.50",
                hostname="my-mac.local",
                mac="02:11:22:33:44:55",
                vendor=PRIVATE_MAC_LABEL,
                rtt_ms=None,
                ports=(),
                is_local=True,
                is_private_mac=True,
            ),
        ]

        colored = ColorFormatter(enabled=True).render_hosts_table(
            hosts=hosts,
            subnet="192.168.1.0/24",
            show_ports=True,
            elapsed_sec=0.42,
        )
        self.assertIn(Ansi.BRIGHT_CYAN, colored)
        self.assertIn(Ansi.MAGENTA, colored)
        self.assertIn("80/http", colored)
        self.assertIn("(* local host)", colored)

        plain = ColorFormatter(enabled=False).render_hosts_table(
            hosts=hosts,
            subnet="192.168.1.0/24",
            show_ports=True,
            elapsed_sec=0.42,
        )
        self.assertNotIn("\033[", plain)
        self.assertIn("router.local", plain)
        self.assertIn("192.168.1.50 *", plain)

    def test_render_ipv6_table(self) -> None:
        neighbors = [
            IPv6Neighbor(ip="fe80::1", mac="44:D9:E7:01:02:03", interface="en0"),
        ]
        rendered = ColorFormatter(enabled=True).render_ipv6_table(neighbors)
        self.assertIn("IPv6 Neighbors", rendered)
        self.assertIn("fe80::1", rendered)
        self.assertIn("Ubiquiti Inc.", rendered)


class TestScannerCli(unittest.TestCase):
    def test_parse_ports_valid_and_invalid(self) -> None:
        self.assertEqual(scanner.parse_ports("443, 22, 80, 22"), [22, 80, 443])
        with self.assertRaises(ValueError):
            scanner.parse_ports("70000")
        with self.assertRaises(ValueError):
            scanner.parse_ports("abc")

    def test_collect_hosts_merges_icmp_arp_and_local_host(self) -> None:
        with patch("scanner.scan_subnet_with_rtt", return_value={"192.168.1.1": 2.0}), patch(
            "scanner.lookup_macs",
            return_value={
                "192.168.1.1": "44:D9:E7:01:02:03",
                "192.168.1.25": "02:AA:BB:CC:DD:EE",
            },
        ), patch(
            "scanner.lookup_arp_hostnames", return_value={"192.168.1.1": "router.local"}
        ), patch(
            "scanner.get_local_ip", return_value="192.168.1.50"
        ), patch(
            "scanner.get_local_mac", return_value="3C:22:FB:11:22:33"
        ), patch(
            "scanner.lookup_hostnames",
            return_value={
                "192.168.1.1": "router.local",
                "192.168.1.25": "N/A",
                "192.168.1.50": "workstation.local",
            },
        ):
            hosts = scanner.collect_hosts(
                subnet="192.168.1.0/24",
                oui_db={"44:D9:E7": "Ubiquiti Inc.", "3C:22:FB": "Apple, Inc."},
                ports=None,
            )

        self.assertEqual([h.ip for h in hosts], ["192.168.1.1", "192.168.1.25", "192.168.1.50"])
        self.assertEqual(hosts[0].discovery_source, "icmp")
        self.assertEqual(hosts[1].discovery_source, "arp")
        self.assertTrue(hosts[1].is_private_mac)
        self.assertEqual(hosts[1].vendor, PRIVATE_MAC_LABEL)
        self.assertTrue(hosts[2].is_local)
        self.assertEqual(hosts[2].mac, "3C:22:FB:11:22:33")

    def test_main_invalid_subnet_returns_nonzero(self) -> None:
        stderr = io.StringIO()
        with patch("sys.stderr", stderr):
            code = scanner.main(["--subnet", "not-a-cidr", "--color", "never"])
        self.assertEqual(code, 1)
        self.assertIn("Invalid subnet", stderr.getvalue())

    def test_main_end_to_end_color_output(self) -> None:
        mock_hosts = [
            HostInfo(
                ip="192.168.1.1",
                hostname="router.local",
                mac="44:D9:E7:01:02:03",
                vendor="Ubiquiti Inc.",
                rtt_ms=1.2,
                ports=(PortResult(22, "ssh", "OpenSSH"),),
            )
        ]
        mock_v6 = [IPv6Neighbor(ip="fe80::1", mac="44:D9:E7:01:02:03", interface="en0")]
        stdout = io.StringIO()
        with patch("scanner.collect_hosts", return_value=mock_hosts), patch(
            "scanner.discover_ipv6_neighbors", return_value=mock_v6
        ), patch("sys.stdout", stdout):
            code = scanner.main(["--subnet", "192.168.1.0/24", "--color", "always"])

        self.assertEqual(code, 0)
        output = stdout.getvalue()
        self.assertIn(Ansi.BRIGHT_CYAN, output)
        self.assertIn("192.168.1.1", output)
        self.assertIn("22/ssh", output)
        self.assertIn("fe80::1", output)


if __name__ == "__main__":
    unittest.main()
