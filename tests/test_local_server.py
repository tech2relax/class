import socket
import unittest
import urllib.request

from core.local_server import PreviewServer, server

from .helpers import SAMPLE, TempCaseMixin


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class LocalServerTests(TempCaseMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        server.stop()

    def tearDown(self):
        server.stop()

    def test_port_check(self):
        port = free_port()
        self.assertTrue(PreviewServer.is_port_free(port))

    def test_start_serve_stop(self):
        port = free_port()
        result = server.start(SAMPLE, port=port, lan=False)
        self.assertTrue(result["ok"])
        self.assertTrue(result["url"].startswith("http://127.0.0.1:"))
        with urllib.request.urlopen(result["url"] + "index.html", timeout=5) as resp:
            body = resp.read().decode("utf-8")
        self.assertIn("Sample Site", body)
        self.assertFalse(server.status()["lan"])
        stopped = server.stop()
        self.assertTrue(stopped["ok"])

    def test_lan_requires_explicit_flag(self):
        port = free_port()
        result = server.start(SAMPLE, port=port, lan=True)
        self.assertTrue(result["ok"])
        self.assertTrue(result["lan"])
        self.assertNotEqual(server.url(), "")

    def test_qr_generation(self):
        out = self.tmp / "qr.png"
        result = server.make_qr("http://127.0.0.1:8765/", out)
        self.assertTrue(result["ok"])
        self.assertTrue(out.exists())
        self.assertGreater(out.stat().st_size, 100)


if __name__ == "__main__":
    unittest.main()
