"""Built-in local HTTP preview server.

Default binding is 127.0.0.1.  LAN exposure is only possible after the caller
passes ``lan=True`` (the desktop UI must first show a clear warning and obtain
explicit permission).  A device-size simulation is never a real Safari test.
"""
from __future__ import annotations

import functools
import http.server
import socket
import threading
from pathlib import Path

DEFAULT_PORT = 8765


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):  # silence per-request console spam
        pass


class PreviewServer:
    def __init__(self):
        self._httpd = None
        self._thread = None
        self.root = None
        self.port = None
        self.lan = False
        self._lan_ip = None

    # -- helpers ----------------------------------------------------------
    @staticmethod
    def is_port_free(port: int, host: str = "127.0.0.1") -> bool:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind((host, int(port)))
            return True
        except OSError:
            return False

    @staticmethod
    def lan_ip() -> str:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect(("8.8.8.8", 80))  # no packets are actually sent
                return sock.getsockname()[0]
        except Exception:
            return "127.0.0.1"

    # -- lifecycle --------------------------------------------------------
    def start(self, root, port=DEFAULT_PORT, lan=False) -> dict:
        if self._httpd:
            return {"ok": False, "error": "server already running"}
        root_p = Path(root).resolve()
        if not root_p.is_dir():
            return {"ok": False, "error": f"not a folder: {root}"}
        host = "0.0.0.0" if lan else "127.0.0.1"
        if not self.is_port_free(port, host):
            return {"ok": False, "error": f"port {port} is not free on {host}"}
        handler = functools.partial(_QuietHandler, directory=str(root_p))
        try:
            self._httpd = http.server.ThreadingHTTPServer((host, int(port)), handler)
        except OSError as exc:
            return {"ok": False, "error": f"could not bind {host}:{port} ({exc})"}
        self._httpd.daemon_threads = True
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        self.root = str(root_p)
        self.port = int(port)
        self.lan = bool(lan)
        self._lan_ip = self.lan_ip() if lan else "127.0.0.1"
        return {"ok": True, "url": self.url(), "lan": self.lan, "port": self.port}

    def stop(self) -> dict:
        if not self._httpd:
            return {"ok": False, "error": "server is not running"}
        self._httpd.shutdown()
        self._httpd.server_close()
        self._httpd = None
        self._thread = None
        return {"ok": True, "stopped": True}

    def status(self) -> dict:
        running = bool(self._httpd)
        return {
            "running": running,
            "url": self.url() if running else None,
            "lan": self.lan,
            "port": self.port,
            "root": self.root,
        }

    def url(self) -> str:
        if not self._httpd:
            return ""
        host = self._lan_ip if self.lan else "127.0.0.1"
        return f"http://{host}:{self.port}/"

    # -- QR ---------------------------------------------------------------
    def make_qr(self, url, out_path) -> dict:
        import qrcode

        path = Path(out_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        img = qrcode.make(url)
        img.save(str(path))
        return {"ok": True, "path": str(path), "url": url}


# Shared instance used by the desktop API.
server = PreviewServer()
