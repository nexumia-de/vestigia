"""The "Client Certificate" group of the setup page and of the
preferences: choose a PKCS #12 or PEM file, its password, remove it.
Nothing is saved before `commit()`; `present()` only lets the HTTP client
use what the group shows, so the first request of the setup already
carries it."""
from gi.repository import Adw, Gio, GLib, Gtk
from phosh_toolkit import tls
from phosh_toolkit.widgets import weakly

NONE = "None"


class CertificateGroup(Adw.PreferencesGroup):
    """`on_apply(message)` is for the preferences: with it the group has
    a button that saves a chosen file and removes act at once;
    `on_apply(message, undo=None)` gets a sentence for a toast or an
    error and, after a remove, the function that undoes it."""

    def __init__(self, window, certificate, on_apply=None):
        super().__init__(
            title="Client Certificate",
            description="Only if your server sits behind a proxy that "
                        "asks for a certificate (mutual TLS)")
        self.window = window
        self.certificate = certificate
        self.on_apply = on_apply
        self.data = None            # a newly chosen file
        self.keep = certificate.saved

        self.row = Adw.ActionRow(title="Certificate")
        choose = Gtk.Button(label="Choose…", valign=Gtk.Align.CENTER)
        choose.add_css_class("flat")
        choose.connect("clicked", weakly(self._on_choose))
        self.remove_button = Gtk.Button(icon_name="user-trash-symbolic",
                                        valign=Gtk.Align.CENTER,
                                        tooltip_text="Remove Certificate")
        self.remove_button.add_css_class("flat")
        self.remove_button.update_property([Gtk.AccessibleProperty.LABEL],
                                           ["Remove Certificate"])
        self.remove_button.connect("clicked", weakly(self._on_remove))
        self.row.add_suffix(self.remove_button)
        self.row.add_suffix(choose)
        self.add(self.row)
        self.password = Adw.PasswordEntryRow(title="Certificate Password")
        self.add(self.password)
        self.apply_button = None
        if on_apply:
            self.apply_button = Gtk.Button(label="Use Certificate",
                                           halign=Gtk.Align.CENTER,
                                           margin_top=12)
            self.apply_button.add_css_class("pill")
            self.apply_button.add_css_class("suggested-action")
            self.apply_button.connect("clicked", weakly(self._on_apply))
            self.add(self.apply_button)
        self._refresh()

    def _refresh(self, name=None):
        self.row.remove_css_class("error")
        if name:
            subtitle = name
        elif self.keep:
            subtitle = self.certificate.describe()
        else:
            subtitle = NONE
        self.row.set_subtitle(GLib.markup_escape_text(subtitle))
        self.remove_button.set_visible(self.keep or self.data is not None)
        self.password.set_visible(self.data is not None
                                  and not tls.is_pem(self.data))
        if self.apply_button:
            self.apply_button.set_visible(self.data is not None)

    def _on_choose(self, *_):
        dialog = Gtk.FileDialog(title="Choose Client Certificate")
        certs = Gtk.FileFilter(name="Certificates (.p12, .pfx, .pem)")
        for pattern in ("*.p12", "*.pfx", "*.pem", "*.crt"):
            certs.add_pattern(pattern)
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(certs)
        dialog.set_filters(filters)
        dialog.open(self.window, None, self._on_chosen)

    def _on_chosen(self, dialog, result):
        try:
            file = dialog.open_finish(result)
        except GLib.Error:
            return  # cancelled
        try:
            data = file.load_bytes(None)[0].get_data()
        except GLib.Error as error:
            self.show_error(error.message)
            return
        self.choose_data(data, file.get_basename())

    def choose_data(self, data, name):
        """Use the certificate file `data` (also for tests)."""
        self.data = data
        self.password.set_text("")
        self._refresh(name)

    def _on_remove(self, *_):
        self.data = None
        self.keep = False
        self.password.set_text("")
        self._refresh()
        if self.on_apply:
            try:
                saved = self.certificate.remove()
            except OSError as error:
                self.keep = self.certificate.saved
                self.show_error(str(error))
                return
            undo = None if saved is None else lambda: self._restore(saved)
            self.on_apply("Certificate removed", undo)

    def _restore(self, saved):
        """Undo of the remove button in the preferences."""
        try:
            self.certificate.restore(saved)
        except OSError as error:
            self.on_apply(str(error))
            return
        self.keep = True
        self._refresh()

    def _on_apply(self, *_):
        try:
            self.commit()
        except (OSError, tls.CertificateError) as error:
            self.show_error(str(error))
            return
        self.on_apply("Certificate saved")

    def show_error(self, message):
        self.row.add_css_class("error")
        self.row.set_subtitle(GLib.markup_escape_text(message))

    def present(self):
        """Let the HTTP client present what the group shows. Raises
        tls.CertificateError (the password row says which one) or
        OSError; the group shows the reason."""
        http = self.certificate.http
        try:
            if self.data is not None:
                http.certificate = tls.load(self.data, self.password.get_text())
            elif self.keep:
                problem = self.certificate.load()
                if problem:
                    raise tls.CertificateError(problem)
            else:
                http.certificate = None
        except (OSError, tls.CertificateError) as error:
            self.show_error(str(error))
            raise

    def commit(self):
        """Save the chosen file or remove the saved one. Raises like
        `present()`."""
        if self.data is not None:
            self.certificate.save(self.data, self.password.get_text())
            self.keep, self.data = True, None
            self.password.set_text("")
        elif not self.keep:
            self.certificate.remove()
        self._refresh()
