"""Demo data: with VESTIGIA_DEMO_DATA=<directory of recorded answers>
(tests/data/dawarich/) the app talks to vestigia.api.recorded instead of
a server and opens the recorded day. For store screenshots
(release.toml) and trying the app; never touches the real settings,
keyring or client certificate. No GTK."""
import os
from datetime import date

from vestigia import secrets, settings
from vestigia.account import Account
from vestigia.api import recorded

ENV = "VESTIGIA_DEMO_DATA"
SERVER = "https://demo.invalid"


def enabled():
    return bool(os.environ.get(ENV))


def folder():
    """Where demo mode keeps its files instead of the real ones."""
    return settings.app_dir("cache", "vestigia") / "demo"


def account():
    """(Account, first day) for demo mode."""
    os.environ[secrets.MEMORY_ENV] = "memory"
    store = settings.Store(folder() / "settings.json")
    http = recorded.RecordedHttp(os.environ[ENV])
    # Its own certificate file: Preferences must not replace or remove
    # the real one.
    result = Account(store, secrets.Secrets(), http,
                     certificate_path=folder() / "client-certificate")
    result.save(SERVER, recorded.KEY, "demo@vestigia.test")
    return result, date.fromisoformat(recorded.DAY)
