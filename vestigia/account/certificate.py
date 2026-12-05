"""The client certificate for a Dawarich server behind mutual TLS: a
private copy of the file the user picked, its PKCS #12 password in the
keyring, and the HTTP client that presents it. No GTK.

Only requests the app makes carry it (phosh_toolkit.http): the Dawarich
server and the upload target, never a host a redirect leads to."""
from phosh_toolkit import tls
from phosh_toolkit.certificate import CertificateFile
from phosh_toolkit.keyring import CERTIFICATE_PASSWORD
from phosh_toolkit.settings import app_dir


class ClientCertificate:
    def __init__(self, settings_store, keyring, http, path=None):
        self.settings_store = settings_store
        self.http = http
        self.file = CertificateFile(
            path or app_dir("data", "vestigia") / "client-certificate", keyring)

    @property
    def saved(self):
        return self.settings_store.load().certificate

    def load(self):
        """Present the saved certificate, if there is one. Returns "" or
        why it can't be used (the file is gone or broken, the keyring has
        lost the password)."""
        if not self.saved:
            self.http.certificate = None
            return ""
        try:
            self.http.certificate = self.file.load()
        except (OSError, tls.CertificateError) as error:
            self.http.certificate = None
            return str(error)
        return ""

    def describe(self):
        """One line for the preferences: whose it is and until when."""
        return self.file.describe() if self.saved else "None"

    def save(self, data, password=""):
        """Keep the file and present it. tls.CertificateError (also
        PasswordNeeded) or OSError before anything is stored."""
        certificate = tls.load(data, password)
        self.file.save(data, password)
        self._remember(True)
        self.http.certificate = certificate

    def remove(self):
        """Forget the certificate; returns what `restore()` needs for
        Undo, or None if the saved one could not be used anyway."""
        try:
            data = self.file.path.read_bytes()
            password = self.file.keyring.lookup(CERTIFICATE_PASSWORD) or ""
            tls.load(data, password)
            saved = (data, password)
        except (OSError, tls.CertificateError):
            saved = None
        self.file.delete()
        self._remember(False)
        self.http.certificate = None
        return saved

    def restore(self, saved):
        """Undo `remove()`. OSError if the file can't be written."""
        self.save(*saved)

    def _remember(self, saved):
        settings = self.settings_store.load()
        settings.certificate = saved
        self.settings_store.save(settings)
