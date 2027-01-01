"""Shared fixtures: private XDG directories and no map tiles for every
test."""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

# The shared package from the sibling checkout, only as a fallback:
# scripts/check.sh puts the commit the Flatpak manifest pins on PYTHONPATH
# and that one must win, or the tests run against the toolkit's main.
sys.path.append(str(Path(__file__).resolve().parents[2] / "phosh-toolkit" / "lib"))


# Set inside the built Flatpak, where CI runs the tests a second time
# (docs/dev-environment.md, "Tests in the shipped runtime").
IN_FLATPAK = Path("/.flatpak-info").is_file()


@pytest.fixture(autouse=True)
def xdg(tmp_path, monkeypatch):
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    # No map tiles from the network in tests.
    monkeypatch.setenv("VESTIGIA_TILES", "off")


class _Dawarich(BaseHTTPRequestHandler):
    """The few answers of a Dawarich server that setup needs."""

    def do_GET(self):
        self.server.requests.append(self.path)
        if self.path == "/api/v1/health":
            body, headers = b'{"status":"ok"}', {"X-Dawarich-Version": "1.18.1"}
        elif self.headers.get("Authorization") == "Bearer good-key":
            user = {"user": {"email": "robin@example.org"}}
            body = json.dumps(user if self.path == "/api/v1/users/me" else {}).encode()
            headers = {}
        else:
            self.send_error(401)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture(scope="session")
def pki(tmp_path_factory):
    """CA, server certificate for 127.0.0.1 and the client certificate as
    PEM and PKCS #12 (password phosh_toolkit.testing.P12_PASSWORD)."""
    from phosh_toolkit.testing import make_pki
    return make_pki(tmp_path_factory.mktemp("pki"))


@pytest.fixture
def trust(pki):
    """A Gio.TlsDatabase that trusts the test CA."""
    from gi.repository import Gio
    return Gio.TlsFileDatabase.new(str(pki / "ca.pem"))


@pytest.fixture
def mtls_server(pki):
    """A Dawarich stand-in on https://127.0.0.1:<port> that requires a
    client certificate signed by the test CA; `requests` lists the paths
    it answered."""
    from phosh_toolkit.testing import server_context
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Dawarich)
    httpd.daemon_threads = True
    httpd.requests = []
    httpd.socket = server_context(pki).wrap_socket(httpd.socket, server_side=True)
    httpd.url = "https://127.0.0.1:%d" % httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture
def memory_keyring(monkeypatch):
    from vestigia import secrets
    monkeypatch.setenv(secrets.MEMORY_ENV, "memory")


@pytest.fixture
def no_errors_in_callbacks(monkeypatch):
    """A handler or a late answer that fails only prints its error."""
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *error: errors.append(error[1]))
    yield
    assert not errors


@pytest.fixture(scope="session")
def app():
    """One application for all tests: a second one with the same id can't
    register on the session bus. Needs a display."""
    from gi.repository import Adw, Gtk

    from vestigia.main import Application
    application = Application()
    application.register(None)
    Adw.init()
    # Under Xvfb the frame clock of an animation (a spinner) is always
    # ready and starves the idle callbacks that deliver worker results
    # (phosh_toolkit.tasks); the real compositor paces frames.
    Gtk.Settings.get_default().props.gtk_enable_animations = False
    yield application
