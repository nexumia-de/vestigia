"""What the tests of the real widgets share."""
import gc
import threading
import time
import weakref
from collections import Counter
from contextlib import contextmanager

from gi.repository import GLib, Gtk
from phosh_toolkit.testing import run_until

from vestigia import secrets, settings
from vestigia.account import Account
from vestigia.api import recorded


def new_account(configured=False, **kwargs):
    account = Account(settings.Store(), secrets.Secrets(),
                      recorded.RecordedHttp(**kwargs))
    if configured:
        account.save("https://dawarich.example.org", recorded.KEY)
    return account


def iterate(times=20):
    ctx = GLib.MainContext.default()
    for _ in range(times):
        while ctx.pending():
            ctx.iteration(False)


def visible_tag(window):
    page = window.nav.get_visible_page()
    return page.get_tag() if page else None


def shown_subtitle(row):
    """The subtitle as the user reads it. row.get_subtitle() is the text in
    libadwaita 1.5 and the markup ("Robin&apos;s") in 1.10."""
    widgets = [row]
    while widgets:
        widget = widgets.pop()
        if isinstance(widget, Gtk.Label) and widget.has_css_class("subtitle"):
            return widget.get_text()
        child = widget.get_first_child()
        while child:
            widgets.append(child)
            child = child.get_next_sibling()
    raise AssertionError("the row has no subtitle label")


def open_recorded_visit(app):
    from datetime import date

    from vestigia.window import Window
    account = new_account(configured=True)
    window = Window(app, account)
    window.present()
    page = window.history
    day = date.fromisoformat(recorded.DAY)
    page.go(day)
    run_until(lambda: page.current and page.current.day == day)
    page.sidebar.visit_rows[0].emit("activated")
    run_until(lambda: visible_tag(window) == "visit")
    return window, account, page, window.nav.get_visible_page()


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


def open_preferences(window):
    from vestigia.preferences import PreferencesDialog
    dialog = PreferencesDialog(window)
    dialog.present(window)
    # libadwaita 1.5 forgets a close() that comes while it opens.
    wait(0.4)
    return dialog


def close_dialog(dialog):
    dialog.close()
    run_until(lambda: dialog.get_parent() is None)


@contextmanager
def answers_held_back(account):
    """The server answers `account` only once the event is set."""
    gate = threading.Event()
    http = account.http
    real = http.request

    def request(*args, **kwargs):
        gate.wait(10)
        return real(*args, **kwargs)
    http.request = request
    try:
        yield gate
    finally:
        gate.set()
