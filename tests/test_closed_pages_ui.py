"""Closed pages and dialogs are freed (#96): each kind is opened over the
recorded answers, closed as the user does, and then nothing may hold it.
What this does not show: the memory of a phone, the GTK of the GNOME
runtime. Needs a display."""
import gc
import os
import sys
import threading
import time
import weakref
from collections import Counter
from datetime import date

import pytest

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    pytest.skip("needs a display", allow_module_level=True)

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk  # noqa: E402
from phosh_toolkit.testing import run_until  # noqa: E402

from vestigia.api import recorded  # noqa: E402

from ui import new_account, visible_tag  # noqa: E402

pytestmark = pytest.mark.usefixtures("memory_keyring")

DAY = date.fromisoformat(recorded.DAY)
TIMES = 3


@pytest.fixture(autouse=True)
def no_errors_in_callbacks(monkeypatch):
    """A handler or a late answer that fails only prints its error."""
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *error: errors.append(error[1]))
    yield
    assert not errors


@pytest.fixture
def window(app):
    from vestigia.window import Window
    account = new_account(configured=True, two_factor=True)
    win = Window(app, account, DAY)
    win.present()
    shown(win)
    yield win
    win.destroy()


@pytest.fixture
def slow(window):
    """Holds the server's answers back until `slow.set()`."""
    gate = threading.Event()
    http = window.account.http
    real = http.request

    def request(*args, **kwargs):
        gate.wait(10)
        return real(*args, **kwargs)
    http.request = request
    yield gate
    gate.set()


def shown(window):
    """The history page with the recorded day."""
    page = window.history
    run_until(lambda: page.current is not None and page._loading == 0)
    return page


def wait(seconds):
    end = time.monotonic() + seconds
    run_until(lambda: time.monotonic() > end)


def parts(widget):
    """Weak references to `widget` and those in it that hold Python data
    (the map, the day bar); the others have no Python object to watch."""
    found, widgets = [], [widget]
    for parent in widgets:      # grows
        if vars(parent):
            found.append(weakref.ref(parent))
        child = parent.get_first_child()
        while child is not None:
            widgets.append(child)
            child = child.get_next_sibling()
    return found


def left(refs):
    """The types of what is still there after a while."""
    end = time.monotonic() + 5
    while any(r() for r in refs) and time.monotonic() < end:
        wait(0.1)
        gc.collect()
    return Counter(type(r()).__name__ for r in refs if r() is not None)


def statistics(window):
    window.show_statistics()
    page = window.nav.get_visible_page()
    run_until(lambda: page.month_rows and page.places.get_description())


def visit(window):
    window.history.sidebar.visit_rows[0].emit("activated")
    page = window.nav.get_visible_page()
    run_until(lambda: page.place_rows)


@pytest.mark.parametrize("open_page", [statistics, visit], ids=lambda f: f.__name__)
def test_a_closed_page_is_freed(window, open_page):
    refs = []
    for _ in range(TIMES):
        open_page(window)
        refs += parts(window.nav.get_visible_page())
        window.nav.pop()
    assert len(refs) >= TIMES
    assert not left(refs)


@pytest.mark.parametrize("open_page", [
    lambda w: w.show_statistics(),
    lambda w: w.history.sidebar.visit_rows[0].emit("activated")],
    ids=["statistics", "visit"])
def test_a_page_closed_before_its_answer_is_freed(window, slow, open_page):
    """The answer finds the page without its content and leaves it so."""
    refs = []
    for _ in range(TIMES):
        open_page(window)
        page = window.nav.get_visible_page()
        assert page is not window.history
        refs += parts(page)
        del page
        window.nav.pop()
    wait(0.3)
    slow.set()
    assert not left(refs)


def test_statistics_closed_before_the_places_are_freed(window, slow):
    """They are asked for once the totals are there."""
    slow.set()
    window.show_statistics()
    page = window.nav.get_visible_page()
    run_until(lambda: page.month_rows)
    slow.clear()
    page._on_year()
    refs = parts(page)
    del page
    window.nav.pop()
    wait(0.2)
    slow.set()
    assert not left(refs)


def open_preferences(window):
    from vestigia.preferences import PreferencesDialog
    dialog = PreferencesDialog(window)
    dialog.present(window)
    # libadwaita 1.5 forgets a close() that comes while it opens.
    wait(0.4)
    return dialog


def close(dialog):
    dialog.close()
    run_until(lambda: dialog.get_parent() is None)


def test_closed_preferences_are_freed(window):
    from vestigia.tracker import config
    store = window.tracking_store
    store.save(config.TrackingSettings(
        mode="significant", distance=70, target_kind=config.TARGET_CUSTOM,
        target_url="https://example.org/points", target_user="robin",
        sync_with_server=False))
    window.account.secrets.store_target_secret("s3cret")
    before = store.load()
    refs = []
    for _ in range(TIMES):
        dialog = open_preferences(window)
        refs += parts(dialog)
        close(dialog)
        del dialog
    assert not left(refs)
    # The rows went without the page taking that for the user's changes.
    assert store.load() == before
    assert window.account.secrets.target_secret() == "s3cret"


def test_preferences_closed_with_a_change_still_send_it(window):
    """The settings go to the account a second after the last change."""
    dialog = open_preferences(window)
    refs = parts(dialog)
    dialog.tracking_page.distance_row.set_value(70)
    close(dialog)
    del dialog
    assert window.tracking_store.load().distance == 70
    assert not left(refs)
    assert [body for method, path, _q, body in window.account.http.requests
            if (method, path) == ("PATCH", "/api/v1/settings/mobile")]


def test_preferences_closed_before_their_answer_are_freed(window, slow):
    dialog = open_preferences(window)
    refs = parts(dialog)
    close(dialog)
    del dialog
    slow.set()
    assert not left(refs)


def test_preferences_closed_with_an_undo_toast_are_freed(window, pki):
    from phosh_toolkit.testing import P12_PASSWORD
    dialog = open_preferences(window)
    group = dialog.certificate_group
    group.choose_data((pki / "client.p12").read_bytes(), "client.p12")
    group.password.set_text(P12_PASSWORD)
    group.apply_button.emit("clicked")
    group.remove_button.emit("clicked")
    del group
    wait(0.1)
    refs = parts(dialog)
    close(dialog)
    del dialog
    assert not left(refs)


def test_about_is_freed(app, window):
    refs = []
    for _ in range(TIMES):
        dialog = app.about_dialog()
        dialog.present(window)
        wait(0.4)
        refs.append(weakref.ref(dialog))
        close(dialog)
        del dialog
    assert not left(refs)


def test_log_out_frees_the_history(window):
    """Also with a page above it; the tracker outlives them."""
    visit(window)
    location = window.history.map.location
    location._running, location._portal = True, Portal()
    refs = parts(window.history) + parts(window.nav.get_visible_page())
    window.log_out()
    window.tracker.emit("changed")
    assert visible_tag(window) == "setup"
    assert not left(refs)
    window.tracker.emit("changed")
    assert not location.running


class Portal:
    def location_monitor_stop(self):
        pass


def test_a_history_closed_before_its_answers_is_freed(window, slow):
    page = window.history
    page.day = date.today()
    page.load()
    page._on_month_shown(page.bar, 2024, 4)
    refs = parts(page)
    del page
    window.log_out()
    wait(0.3)
    slow.set()
    assert not left(refs)
    assert visible_tag(window) == "setup"


def test_undo_after_log_out_leaves_the_closed_history_alone(window):
    """The toast of a changed visit stays on the window."""
    visit(window)
    toasts = []
    window.toast_with_undo = lambda title, undo=None, on_dismissed=None: \
        toasts.append((undo, on_dismissed))
    page = window.nav.get_visible_page()
    page.decline_button.emit("clicked")
    window.log_out()
    wait(0.2)
    undo, _dismissed = toasts.pop()
    undo()
    page.actions._changed()


def test_signing_in_frees_the_setup(window):
    """With a two-factor code: two pages go at once."""
    window.log_out()
    page = window.nav.get_visible_page()
    page.email_row.set_text("demo@vestigia.test")
    page.password_row.set_text(recorded.PASSWORD)
    page.login_button.emit("clicked")
    run_until(lambda: visible_tag(window) == "otp")
    otp = window.nav.get_visible_page()
    refs = parts(page) + parts(otp)
    otp.code_row.set_text(recorded.OTP)
    otp.button.emit("clicked")
    del page, otp
    run_until(lambda: visible_tag(window) == "history")
    assert not left(refs)


def ask_for_code(window, slow):
    """Sign in up to the page for the two-factor code."""
    slow.set()
    page = window.nav.get_visible_page()
    page.email_row.set_text("demo@vestigia.test")
    page.password_row.set_text(recorded.PASSWORD)
    page.login_button.emit("clicked")
    run_until(lambda: visible_tag(window) == "otp")
    slow.clear()
    return window.nav.get_visible_page()


def with_key(window, slow):
    page = window.nav.get_visible_page()
    page.key_row.set_text(recorded.KEY)
    page.key_button.emit("clicked")


def with_password(window, slow):
    page = window.nav.get_visible_page()
    page.email_row.set_text("demo@vestigia.test")
    page.password_row.set_text(recorded.PASSWORD)
    page.login_button.emit("clicked")


def with_code(window, slow):
    otp = ask_for_code(window, slow)
    otp.code_row.set_text(recorded.OTP)
    otp.button.emit("clicked")


@pytest.mark.parametrize("sign_in", [with_key, with_password, with_code],
                         ids=lambda f: f.__name__)
def test_undo_wins_over_a_sign_in_that_still_runs(window, slow, sign_in):
    """Log Out's Undo while the server checks: the old account comes back
    and the late answer changes nothing."""
    saved = (window.account.server_url, recorded.KEY, "demo@vestigia.test")
    window.log_out()
    window.nav.get_visible_page().url_row.set_text("https://other.example.org")
    sign_in(window, slow)
    refs = [ref for page in window.nav.get_navigation_stack() for ref in parts(page)]
    window._undo_log_out(saved)
    wait(0.2)
    slow.set()
    assert not left(refs)
    assert window.account.server_url == saved[0]
    assert visible_tag(window) == "history"


def test_undo_after_log_out_presents_the_saved_certificate(window, slow, pki):
    """The sign-in that Undo drops was tried without the certificate; the
    old account needs it again."""
    from phosh_toolkit.testing import P12_PASSWORD
    account = window.account
    account.certificate.save((pki / "client.p12").read_bytes(), P12_PASSWORD)
    saved = (account.server_url, recorded.KEY, "demo@vestigia.test")
    window.log_out()
    window.nav.get_visible_page().certificate.remove_button.emit("clicked")
    with_key(window, slow)
    assert account.http.certificate is None
    window._undo_log_out(saved)
    assert account.http.certificate is not None
    wait(0.2)
    slow.set()
    shown(window)
    assert account.certificate.saved and account.http.certificate is not None


def test_a_code_page_closed_before_its_answer_is_freed(window, slow):
    window.log_out()
    otp = ask_for_code(window, slow)
    otp.code_row.set_text("000000")
    otp.button.emit("clicked")
    refs = parts(otp)
    del otp
    window.nav.pop()
    wait(0.2)
    slow.set()
    assert not left(refs)
    assert visible_tag(window) == "setup"


def test_rows_of_the_sidebar_do_not_pile_up(window):
    """Another day replaces the visits."""
    page = window.history
    refs = [weakref.ref(row) for row in page.sidebar.visit_rows]
    assert refs and isinstance(refs[0](), Gtk.Widget)
    page.show_day(page.current)
    assert not left(refs)
