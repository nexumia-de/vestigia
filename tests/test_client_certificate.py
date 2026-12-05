"""A client certificate for a Dawarich server behind mutual TLS: the
account keeps it, the HTTP client presents it, the right requests only."""
import os
import stat

import pytest
from phosh_toolkit import tls
from phosh_toolkit.http import CERTIFICATE_REQUIRED, Client, HttpError
from phosh_toolkit.testing import P12_PASSWORD

from vestigia import USER_AGENT, secrets, settings
from vestigia.account import Account
from vestigia.account.errors import describe


@pytest.fixture(autouse=True)
def memory_keyring(monkeypatch):
    monkeypatch.setenv(secrets.MEMORY_ENV, "memory")


@pytest.fixture
def make_account(trust):
    shared = secrets.Secrets()

    def make():
        http = Client(USER_AGENT)
        http.tls_database = trust
        return Account(settings.Store(), shared, http)
    return make


def p12(pki):
    return (pki / "client.p12").read_bytes()


def test_server_asks_for_the_certificate(make_account, mtls_server):
    with pytest.raises(HttpError) as error:
        make_account().client(mtls_server.url).health()
    assert error.value.kind == CERTIFICATE_REQUIRED
    assert "under Client Certificate" in describe(error.value)


def test_saved_certificate_is_presented_after_a_restart(make_account, mtls_server, pki):
    account = make_account()
    account.certificate.save(p12(pki), P12_PASSWORD)
    assert account.client(mtls_server.url).health() == "1.18.1"
    # A new start reads it from the files and the keyring.
    again = make_account()
    assert again.certificate.saved
    assert again.client(mtls_server.url, api_key="good-key").me() == {
        "email": "robin@example.org"}
    assert "Robin's phone" in again.certificate.describe()


def test_pem_without_a_password(make_account, mtls_server, pki):
    account = make_account()
    account.certificate.save((pki / "client-combined.pem").read_bytes())
    assert account.client(mtls_server.url).health() == "1.18.1"


def test_certificate_is_kept_privately(make_account, pki):
    account = make_account()
    account.certificate.save(p12(pki), P12_PASSWORD)
    path = account.certificate.file.path
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert P12_PASSWORD not in settings.Store().path.read_text()
    assert P12_PASSWORD not in path.read_text(errors="ignore")
    assert account.secrets.keyring.lookup("certificate-password") == P12_PASSWORD


def test_wrong_password_saves_nothing(make_account, pki):
    account = make_account()
    with pytest.raises(tls.PasswordNeeded):
        account.certificate.save(p12(pki), "wrong")
    with pytest.raises(tls.CertificateError):
        account.certificate.save(b"not a certificate", "")
    assert not account.certificate.saved
    assert not account.certificate.file.path.exists()
    assert account.http.certificate is None


def test_remove_forgets_the_certificate(make_account, mtls_server, pki):
    account = make_account()
    account.certificate.save(p12(pki), P12_PASSWORD)
    account.certificate.remove()
    assert not account.certificate.saved
    assert not account.certificate.file.path.exists()
    assert account.secrets.keyring.lookup("certificate-password") is None
    with pytest.raises(HttpError) as error:
        make_account().client(mtls_server.url).health()
    assert error.value.kind == CERTIFICATE_REQUIRED


def test_lost_file_is_reported_not_fatal(make_account, pki):
    account = make_account()
    account.certificate.save(p12(pki), P12_PASSWORD)
    account.certificate.file.path.unlink()
    again = make_account()
    assert again.http.certificate is None
    assert again.certificate.describe().startswith("Can't be used")


def test_log_out_keeps_the_certificate(make_account, pki):
    account = make_account()
    account.certificate.save(p12(pki), P12_PASSWORD)
    account.save("https://dawarich.example.org", "good-key")
    account.log_out()
    assert account.certificate.saved and account.http.certificate is not None


def test_undo_of_remove_brings_it_back(make_account, mtls_server, pki):
    account = make_account()
    account.certificate.save(p12(pki), P12_PASSWORD)
    saved = account.certificate.remove()
    account.certificate.restore(saved)
    assert account.certificate.saved
    assert account.secrets.keyring.lookup("certificate-password") == P12_PASSWORD
    assert make_account().client(mtls_server.url).health() == "1.18.1"


def test_remove_of_an_unusable_certificate_has_no_undo(make_account, pki):
    account = make_account()
    account.certificate.save(p12(pki), P12_PASSWORD)
    account.certificate.file.path.unlink()
    assert account.certificate.remove() is None
    assert not account.certificate.saved


def test_demo_mode_keeps_the_real_certificate(make_account, pki, monkeypatch, tmp_path):
    from vestigia import demo
    account = make_account()
    account.certificate.save(p12(pki), P12_PASSWORD)
    real = account.certificate.file.path
    monkeypatch.setenv(demo.ENV, str(tmp_path))
    shown, _ = demo.account()
    assert shown.certificate.file.path != real
    shown.certificate.remove()
    assert real.exists()
