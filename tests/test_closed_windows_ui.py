"""A closed window is freed while the app runs on, as while it tracks
(#99): windows are opened and closed over the account and the tracker
that outlive them, and then nothing may hold them. Answers that come
after that must not fail, and what they save is saved. What this does not
show: the memory of a phone, the GTK of the GNOME runtime, the portals.
Needs a display."""
import os
from datetime import date

import pytest

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    pytest.skip("needs a display", allow_module_level=True)

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gio, GObject  # noqa: E402
from phosh_toolkit import closing  # noqa: E402
from phosh_toolkit.testing import run_until  # noqa: E402

from vestigia.api import recorded  # noqa: E402
from vestigia.tracker import config  # noqa: E402
from vestigia.tracking import service  # noqa: E402

from ui import (answers_held_back, close_dialog, left, new_account,  # noqa: E402
                open_preferences, parts, shown, visible_tag, wait)

pytestmark = pytest.mark.usefixtures("memory_keyring", "no_errors_in_callbacks")

DAY = date.fromisoformat(recorded.DAY)
TIMES = 3


class Source(GObject.Object):
    """Stands in for the location portal."""
    __gsignals__ = {
        "fix": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
        "failed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }
    parents = []

    def __init__(self, mode, distance, clock):
        super().__init__()

    def start(self, window):
        # Not the window itself: the test must not hold it.
        self.parents.append(window is not None)

    def stop(self):
        pass


class Rig:
    """The app's part that outlives its windows."""

    def __init__(self, app, configured=True):
        self.app = app
        self.account = new_account(configured=configured, two_factor=True)
        self.tracker = service.Tracker(self.account, config.Store())
        self.window = None

    def open(self):
        """Another window, as the app opens it after the last one was
        closed."""
        from vestigia.window import Window
        self.window = Window(self.app, self.account, DAY, self.tracker)
        self.window.present()
        run_until(self.window.get_mapped)
        return self.window

    def close(self):
        """As the user does; weak references to the window and what is in
        it."""
        window, self.window = self.window, None
        refs = [window.weak_ref(), *parts(window)]
        window.close()
        wait(0.1)
        return refs

    def listeners(self):
        """Whether a handler of a window is still on the tracker."""
        return any(GObject.signal_has_handler_pending(
            self.tracker, GObject.signal_lookup(name, service.Tracker), 0, True)
            for name in ("changed", "point"))


@pytest.fixture
def rig(app, monkeypatch):
    monkeypatch.setattr(service, "Source", Source)
    monkeypatch.setattr(Source, "parents", [])
    made = Rig(app)
    yield made
    if made.window is not None:
        made.window.destroy()
    made.tracker.stop()


@pytest.fixture
def slow(rig):
    """Holds the server's answers back until `slow.set()`."""
    with answers_held_back(rig.account) as gate:
        yield gate


def requests(rig, method, path):
    return [body for m, p, _query, body in rig.account.http.requests
            if (m, p) == (method, path)]


# What was done in the window before it is closed

def nothing(rig):
    pass


def history(rig):
    shown(rig.window)


def visit(rig):
    shown(rig.window).sidebar.visit_rows[0].emit("activated")
    page = rig.window.nav.get_visible_page()
    run_until(lambda: page.place_rows)


def statistics(rig):
    rig.window.show_statistics()
    page = rig.window.nav.get_visible_page()
    run_until(lambda: page.month_rows and page.places.get_description())


def after_preferences(rig):
    close_dialog(open_preferences(rig.window))


def tracking(rig):
    rig.window.history.record_button.set_active(True)
    assert rig.tracker.running


def signed_out(rig):
    if rig.account.configured:
        rig.window.log_out()
    assert visible_tag(rig.window) == "setup"


@pytest.mark.parametrize("use", [
    nothing, history, visit, statistics, after_preferences, tracking,
    signed_out], ids=lambda f: f.__name__)
def test_closed_windows_are_freed(rig, use):
    refs = []
    for _ in range(TIMES):
        rig.open()
        use(rig)
        refs += rig.close()
    assert not left(refs)
    assert not rig.listeners()


def test_a_window_destroyed_under_its_preferences_is_freed(rig):
    """close() would only close the dialog."""
    window = rig.open()
    dialog = open_preferences(window)
    dialog.tracking_page.url_row.grab_focus()
    refs = [window.weak_ref(), *parts(window), *parts(dialog)]
    del dialog
    rig.window = None
    window.destroy()
    del window
    assert not left(refs)
    assert not rig.listeners()


def test_tracking_goes_on_without_the_window_that_started_it(rig):
    """New settings start the source again: no closed window as the
    parent of the portal's dialog."""
    rig.open()
    tracking(rig)
    refs = rig.close()
    assert not left(refs)
    settings = rig.tracker.settings_store.load()
    settings.distance += 50
    rig.tracker.settings_store.save(settings)
    rig.tracker.reload()
    assert rig.tracker.running
    assert Source.parents == [True, False]


def test_a_closed_window_leaves_the_tracker_the_next_one(rig):
    """The second window started it while the first was still open."""
    first = rig.open()
    second = rig.open()
    tracking(rig)
    first.close()
    run_until(lambda: closing.closed(first))
    assert rig.tracker.window is second


# Late answers

def test_a_window_closed_before_its_answers_is_freed(rig, slow):
    rig.open()
    refs = rig.close()
    wait(0.2)
    slow.set()
    assert not left(refs)
    # What the account says of itself is kept for the next window.
    assert rig.account.email == "demo@vestigia.test"


def test_a_rejected_key_is_left_to_the_next_window(rig, slow):
    """It asks again and says why it wants another one; the closed
    window's answer could take away a key saved meanwhile."""
    key = rig.account.secrets.api_key()
    rig.account.http.key = "another"
    rig.open()
    refs = rig.close()
    slow.set()
    assert not left(refs)
    assert rig.account.secrets.api_key() == key
    window = rig.open()
    run_until(lambda: visible_tag(window) == "setup")
    assert window.nav.get_visible_page().banner.get_revealed()
    assert not rig.account.configured


def test_a_server_too_old_is_no_error_without_the_window(rig):
    from vestigia.api.client import TOO_OLD
    window = rig.open()
    rig.close()
    error = Exception("too old")
    error.kind = TOO_OLD
    window._on_health(None, error)


def test_a_declined_visit_is_sent_when_the_window_closes(rig):
    """It waits for its Undo toast, which goes with the window."""
    rig.open()
    visit(rig)
    declined = shown(rig.window).current.visits[0].visit_id
    rig.window.nav.get_visible_page().decline_button.emit("clicked")
    path = f"/api/v1/visits/{declined}"
    wait(0.3)
    assert not requests(rig, "PATCH", path)
    refs = rig.close()
    run_until(lambda: requests(rig, "PATCH", path))
    assert not left(refs)
    assert [body["visit"]["status"] for body in requests(rig, "PATCH", path)] \
        == ["declined"]


def test_a_toast_without_the_window_counts_as_dismissed(rig):
    window = rig.open()
    rig.close()
    sent = []
    window.toast_with_undo("Visit declined", on_dismissed=lambda: sent.append(1))
    window.toast_with_undo("Visit confirmed", lambda: None)
    assert sent == [1]


def test_a_visit_confirmed_as_the_window_closes(rig, slow):
    """Its toast finds no window."""
    slow.set()
    rig.open()
    visit(rig)
    slow.clear()
    rig.window.nav.get_visible_page().confirm_button.emit("clicked")
    refs = rig.close()
    slow.set()
    assert not left(refs)


def test_an_export_answered_without_the_window_is_saved(rig, tmp_path):
    from vestigia.tracking import export
    window = rig.open()
    rig.close()
    target = tmp_path / "day.gpx"
    export.save(window, Gio.File.new_for_path(str(target)), b"<gpx/>")
    assert target.read_bytes() == b"<gpx/>"


# A sign-in that still runs when its window is closed

def with_key(rig, slow):
    page = rig.window.nav.get_visible_page()
    page.key_row.set_text(recorded.KEY)
    page.key_button.emit("clicked")


def with_code(rig, slow):
    slow.set()
    page = rig.window.nav.get_visible_page()
    page.email_row.set_text("demo@vestigia.test")
    page.password_row.set_text(recorded.PASSWORD)
    page.login_button.emit("clicked")
    run_until(lambda: visible_tag(rig.window) == "otp")
    slow.clear()
    otp = rig.window.nav.get_visible_page()
    otp.code_row.set_text(recorded.OTP)
    otp.button.emit("clicked")


@pytest.fixture
def signing_in(rig):
    rig.account.log_out()
    rig.open()
    rig.window.nav.get_visible_page().url_row.set_text("https://new.example.org")
    return rig


@pytest.mark.parametrize("sign_in", [with_key, with_code],
                         ids=lambda f: f.__name__)
def test_a_sign_in_counts_without_its_window(signing_in, slow, sign_in):
    rig = signing_in
    sign_in(rig, slow)
    refs = rig.close()
    wait(0.2)
    slow.set()
    run_until(lambda: rig.account.configured)
    assert rig.account.server_url == "https://new.example.org"
    assert rig.account.email == "demo@vestigia.test"
    assert not left(refs)
    assert visible_tag(rig.open()) == "history"


def test_a_password_that_needs_a_code_ends_with_its_window(signing_in, slow):
    """Nobody can enter the code any more."""
    rig = signing_in
    page = rig.window.nav.get_visible_page()
    page.email_row.set_text("demo@vestigia.test")
    page.password_row.set_text(recorded.PASSWORD)
    page.login_button.emit("clicked")
    del page
    refs = rig.close()
    slow.set()
    assert not left(refs)
    assert not rig.account.configured


def test_a_late_sign_in_does_not_replace_a_newer_one(signing_in, slow):
    """The user signed in elsewhere from the next window meanwhile."""
    rig = signing_in
    with_key(rig, slow)
    refs = rig.close()
    rig.account.save("https://newer.example.org", recorded.KEY, "new@example.org")
    slow.set()
    assert not left(refs)
    assert rig.account.server_url == "https://newer.example.org"
    assert rig.account.email == "new@example.org"
