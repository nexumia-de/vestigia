---
type: Concept
title: Client certificate (mutual TLS)
description: How Travel Log reaches a Dawarich server, or an upload target, behind a proxy that asks for a client certificate - where the certificate and its password are kept, which requests carry it, and what is not covered.
tags: [mtls, tls, client-certificate, keyring, security, account]
resource: ../vestigia/account/certificate.py
generated: { by: claude-code/2.1.330, at: 2026-12-05T18:30:00Z }
sources:
  - id: toolkit-mtls
    title: phosh-toolkit, Shared connection and playback, "Mutual TLS"
    url: ../../phosh-toolkit/docs/shared-connection.md
---

# Why

The owner's servers are reachable from outside only through a reverse
proxy that requires a client certificate (issue 51); Ephyra and Nauta
already handle this. Travel Log uses the same shared code
(`phosh_toolkit.tls`, `certificate`, `http`), so the behaviour and the
error kinds are the same.

# What it does

- **One certificate for the app**, optional. It is chosen on the setup
  page (group "Client Certificate", before the log-in) or later in
  Preferences → General → Client Certificate. A PKCS #12 file (`.p12`,
  `.pfx`, with password) or a PEM file with certificate and unencrypted
  key.
- **Storage** (`vestigia/account/certificate.py`): a private copy
  (mode 600) in `$XDG_DATA_HOME/vestigia/client-certificate`; the PKCS #12
  password in the keyring under `certificate-password`; the settings file
  only holds the flag `certificate`. Demo mode keeps its own copy next to
  its settings in the cache, so it never replaces or removes the real
  one. Nothing is saved before the file
  has been read with its password; a wrong password shows "Wrong
  password" and changes nothing.
- **Setup**: the page lets the HTTP client present the chosen file before
  the first request (health check, log-in, key check), so a server behind
  mutual TLS can be set up at all. The file is saved only after the
  account was verified.
- **Preferences**: "Use Certificate" saves a newly chosen file, the bin
  button removes the saved one at once and the dialog's toast offers
  Undo (file and password are kept in memory until then). The day is
  fetched again afterwards.
- **Errors**: a server that wants a certificate and gets none ends as
  `certificate-required`; the banner or the state page says "The server
  asks for a client certificate. Choose yours under Client Certificate."
  A saved certificate that can't be read any more (file gone, password
  lost with a locked keyring) is not fatal: the app starts without it and
  the preferences row says "Can't be used: …".
- **Log out keeps the certificate.** It belongs to the server, not to the
  account; the setup page shows it again. Undo presents the saved one
  again, whatever a sign-in tried in between.

# Which requests carry it

The app's `phosh_toolkit.http.Client` presents the certificate to the
host of every request the app makes: the Dawarich server and a custom
upload target ("Other Server"), when they ask for one. It never goes to a
host a redirect leads to (`Client.certificate_hosts` stays empty).
"Report a Problem…" uses a second client with the same `User-Agent`, so
GitHub never sees the certificate. Map tiles go through libshumate's own
session and carry none.

# Not covered

- A private CA for the server certificate: the system's CAs are used,
  as in the other apps.
- A reverse proxy's own web login (SSO) in front of the server: no login
  window (`proxy_login`) is built in; the error text of the server is
  shown.
- Tested against a local HTTPS server that requires a certificate signed
  by a test CA (`tests/test_client_certificate.py`, `tests/test_ui.py`),
  not against the owner's proxy: [owner checks](owner-checks.md).
