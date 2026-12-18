from __future__ import annotations

import socket
import threading
import unittest
from unittest.mock import patch

from netlib.host.info import lookup_hostname, lookup_hostnames
from netlib.ports.scan import PortResult, _clean_banner, scan_port, scan_ports


class TestHostInfo(unittest.TestCase):
    def test_lookup_hostname_reverse_dns(self) -> None:
        with patch("socket.gethostbyaddr", return_value=("printer.local.", [], ["192.168.1.5"])):
            self.assertEqual(lookup_hostname("192.168.1.5"), "printer.local")

    def test_lookup_hostname_arp_fallback(self) -> None:
        with patch("socket.gethostbyaddr", side_effect=socket.herror("unknown")):
            self.assertEqual(
                lookup_hostname("192.168.1.1", arp_hostnames={"192.168.1.1": "router.lan"}),
                "router.lan",
            )

    def test_lookup_hostname_returns_na_on_failure(self) -> None:
        with patch("socket.gethostbyaddr", side_effect=OSError("no dns")):
            self.assertEqual(lookup_hostname("192.168.1.99"), "N/A")

    def test_lookup_hostnames_concurrent(self) -> None:
        def fake_lookup(ip: str) -> tuple[str, list[str], list[str]]:
            if ip == "192.168.1.1":
                return ("gw.local", [], [ip])
            raise socket.herror("not found")

        with patch("socket.gethostbyaddr", side_effect=fake_lookup):
            result = lookup_hostnames(["192.168.1.1", "192.168.1.2"])
        self.assertEqual(result, {"192.168.1.1": "gw.local", "192.168.1.2": "N/A"})


class TestPortScan(unittest.TestCase):
    def test_clean_banner_prefers_http_server_header(self) -> None:
        raw = b"HTTP/1.1 200 OK\r\nServer: nginx/1.24.0\r\nContent-Length: 0\r\n\r\n"
        self.assertEqual(_clean_banner(raw), "nginx/1.24.0")

    def test_clean_banner_first_line_for_ssh(self) -> None:
        raw = b"SSH-2.0-OpenSSH_9.6\r\n"
        self.assertEqual(_clean_banner(raw), "SSH-2.0-OpenSSH_9.6")

    def test_scan_port_and_scan_ports_against_local_server(self) -> None:
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", 0))
        open_port = server.getsockname()[1]
        server.listen(2)

        def serve_once() -> None:
            for _ in range(2):
                try:
                    conn, _ = server.accept()
                except OSError:
                    break
                with conn:
                    conn.sendall(b"SSH-2.0-TestBanner\r\n")

        thread = threading.Thread(target=serve_once, daemon=True)
        thread.start()

        # Find a closed port by binding and closing an ephemeral socket.
        closed_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        closed_sock.bind(("127.0.0.1", 0))
        closed_port = closed_sock.getsockname()[1]
        closed_sock.close()

        try:
            single = scan_port("127.0.0.1", open_port, timeout=0.5, read_banner=True)
            self.assertIsNotNone(single)
            assert single is not None
            self.assertEqual(single.port, open_port)
            self.assertEqual(single.banner, "SSH-2.0-TestBanner")

            results = scan_ports(
                "127.0.0.1",
                ports=[closed_port, open_port],
                timeout=0.5,
                read_banner=True,
            )
            self.assertEqual(len(results), 1)
            self.assertIsInstance(results[0], PortResult)
            self.assertEqual(results[0].port, open_port)
        finally:
            server.close()
            thread.join(timeout=1.0)


if __name__ == "__main__":
    unittest.main()
