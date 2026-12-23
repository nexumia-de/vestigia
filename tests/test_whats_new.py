"""What's New after an update, through real starts of the application.
Needs a display (scripts/check.sh runs pytest under Xvfb)."""
import itertools
import json
import os
from pathlib import Path

import pytest

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    pytest.skip("needs a display", allow_module_level=True)

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw  # noqa: E402

from vestigia import APP_ID, VERSION, demo, secrets  # noqa: E402

NUMBERS = itertools.count(1)


@pytest.fixture(autouse=True)
def memory_keyring(monkeypatch):
    monkeypatch.setenv(secrets.MEMORY_ENV, "memory")


@pytest.fixture
def toasts(monkeypatch):
    """The toasts of every window, in order."""
    shown = []
    monkeypatch.setattr(Adw.ToastOverlay, "add_toast",
                        lambda overlay, toast: shown.append(toast))
    return shown


@pytest.fixture
def start():
    """Start the application as a new process would. One process can
    export an id on the session bus only once, so each start has its own
    there; the app itself still sees the real one."""
    from vestigia.main import Application
    started = []

    def run():
        app = Application()
        app.set_application_id(f"{APP_ID}.Start{next(NUMBERS)}")
        app.get_application_id = lambda: APP_ID
        app.register(None)
        started.append(app)
        return app

    yield run
    for app in started:
        for window in app.get_windows():
            window.destroy()


def state_file():
    return Path(os.environ["XDG_DATA_HOME"]) / APP_ID / "whats-new.json"


def last_ran(version, path=None):
    path = path or state_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, "account": {"version": version}}))


def kept_version(path=None):
    return json.loads((path or state_file()).read_text())["account"]["version"]


def test_one_toast_after_an_update(start, toasts):
    last_ran("0.1.0")
    app = start()
    app.activate()
    app.activate()
    assert [t.get_action_name() for t in toasts] == ["app.whats-new"]
    assert toasts[0].get_title() == f"Updated to {VERSION.removesuffix('.0')}"
    assert kept_version() == VERSION
    # The next start of the same version.
    start().activate()
    assert len(toasts) == 1


def test_no_toast_on_a_fresh_install(start, toasts):
    start().activate()
    assert toasts == [] and kept_version() == VERSION


def test_a_start_in_the_background_keeps_the_toast(start, toasts):
    last_ran("0.1.0")
    app = start()
    app.resume_tracking(None)  # what --background does
    assert toasts == [] and kept_version() == "0.1.0"
    app.activate()
    assert len(toasts) == 1


def test_demo_mode_leaves_the_real_version_alone(start, toasts, monkeypatch):
    data = Path(__file__).parent / "data" / "dawarich"
    monkeypatch.setenv(demo.ENV, str(data))
    last_ran("0.1.0")
    start().activate()
    assert toasts == [] and kept_version() == "0.1.0"
    assert kept_version(demo.folder() / "whats-new.json") == VERSION
