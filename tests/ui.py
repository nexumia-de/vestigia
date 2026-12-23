"""What the tests of the real widgets share."""
from gi.repository import GLib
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
