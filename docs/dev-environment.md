---
type: Playbook
title: Development environment
description: Network hosts, the local Dawarich server for tests, how tests work without a server, and the tests inside the shipped GNOME runtime.
tags: [development, network, cloud, testing]
generated: { by: claude-code/2.1.358, at: 2027-01-01T17:00:00Z }
---

# Required hosts

| Host | Used for |
|---|---|
| `registry-1.docker.io`, `auth.docker.io`, `production.cloudflare.docker.com` | Docker images for the local Dawarich server; pulled on 2026-10-27 |
| `tile.openstreetmap.org` | Base map tiles; answered on 2026-10-27 |
| `dawarich.app` | Dawarich documentation (docs only); proxy `403` on 2026-10-27 even after `*.dawarich.app` was allowed: the wildcard does not cover the bare domain |
| `github.com` | Dawarich source (read with git; the session proxy serves anonymous clones of public repositories), Flatpak sources |
| `owntracks.org` | OwnTracks booklet (docs only; read from its GitHub repository instead); proxy `403` on 2026-10-27, also after `*.owntracks.org` was allowed (bare domain) |
| `www.topografix.com` | GPX 1.1 schema, downloaded by `scripts/check.sh` for `tests/test_gpx.py`; answered on 2026-10-27 and 2026-11-22, proxy `403` on 2026-12-23. Without it the script takes the copy in Ubuntu's package `pytrainer` |
| `download.gnome.org` | libshumate source archive for the Flatpak build; answered on 2026-10-27 |

Plus the toolkit's needs (Flathub, apt, GitHub). In a cloud agent
environment the hosts go under the environment's network access
settings (allowed domains).

# Working without a server

- Tests use real answers recorded from a Dawarich server and stored in
  `tests/data/dawarich/`, one JSON file per answer (request, status,
  headers, body, `recorded` with server version and date), with the API
  key, password, 2FA secret and challenge tokens replaced by
  `REDACTED`. Recordings from a personal server must also shift home
  positions (shifted, not invented) and replace e-mail addresses.
- Record again with the local server running:
  `python3 dev/dawarich/record.py` (standard library only). It uploads
  `tests/data/source/gpx_track_multiple_segments.gpx`, a real OsmAnd
  recording from Dawarich's test fixtures, asks for a track
  recalculation, creates one suggested visit through the API, and turns
  2FA on and off again for the login answers. Start from a fresh server
  (`docker compose -f dev/dawarich/compose.yml down -v`, then `up.sh`),
  otherwise ids and the recalculation answer differ.
- A second upload receiver, OwnTracks Recorder 1.0.7, runs from
  `dev/owntracks/compose.yml` (image pinned by digest, HTTP on
  `127.0.0.1:8083`, MQTT off); `python3 dev/owntracks/record.py` records
  its answers into `tests/data/owntracks/`. Checked 2026-11-22.
- Where the dev server cannot produce an answer (countries and cities
  need reverse geocoding), `tests/data/documented/` holds the examples
  of Dawarich's own OpenAPI description, each marked
  `"documented": {"recorded": false, "source": …}`; never as recordings.
- Never replace missing live answers with invented samples.
- Demo mode: `VESTIGIA_DEMO_DATA=tests/data/dawarich` makes the app
  answer from these recordings (`vestigia/demo.py`), open the recorded
  day 2024-04-21, keep the key in memory and its settings under
  `$XDG_CACHE_HOME/vestigia/demo/`. The store screenshots in
  `release.toml` use it (`day`, and `summary` through the action
  `app.show-summary`, also F9). Checked locally at 360×720:

  ```sh
  ../phosh-toolkit/scripts/screenshot.sh -e VESTIGIA_DEMO_DATA=$PWD/tests/data/dawarich -- /usr/bin/python3.12 -m vestigia
  ```

# Local Dawarich server

`dev/dawarich/up.sh` starts Dawarich with PostGIS and Redis in the
versions `dev/dawarich/compose.yml` pins (by digest, updated by
Dependabot; the file is adapted from Dawarich's
`docker/docker-compose.yml`), creates the account
`demo@vestigia.test` / `vestigia-demo-password` and prints its API key.
The server listens on `127.0.0.1:3000` only. Secrets are random per
checkout in `dev/dawarich/.env` (git-ignored); 2FA keys are set so
two-factor login can be tested. Stop and wipe with
`docker compose -f dev/dawarich/compose.yml down -v`.

The server is usually newer than the recordings in
`tests/data/dawarich/`, which stay at the oldest supported version
([decision](decisions/minimum-server-version.md)); how the two compare is
in [Dawarich API](dawarich-api.md#compared-with-1250).

Works in the cloud container (checked 2026-10-27 with Dawarich 1.18.1,
2026-12-22 with 1.25.0): the Docker daemon is not running there by
default, `up.sh` starts it; the first start pulls about 1 GB of images
and takes about two minutes.

The PostgreSQL 18 image keeps its data in a subdirectory of
`/var/lib/postgresql` and exits when a volume is mounted at
`/var/lib/postgresql/data`, as `compose.yml` did until 2026-12-22. A
volume from before then is not usable: wipe it with the command above.

# Building and checking the app

Before every push:

```sh
scripts/check.sh
```

It is what CI's `test` job runs: it installs missing apt packages,
fetches phosh-toolkit at the commit the manifest pins into
`.phosh-toolkit/`, validates the metadata, downloads the GPX 1.1 schema
when it is missing and runs the tests through the toolkit's
`scripts/test-session.sh`: under Xvfb, with a D-Bus session and a private
`XDG_RUNTIME_DIR` of their own, so it is safe inside a real desktop or
Phosh session. Do not run the tests there with `dbus-run-session` alone
([why](../../phosh-toolkit/docs/check-command.md#the-session-of-the-tests)).
Arguments go to pytest (`scripts/check.sh tests/test_gpx.py`).
Shared description, also of what it does not cover:
[check command](../../phosh-toolkit/docs/check-command.md). Checked on
2026-12-23 in the cloud container, as root.

pytest started by hand uses the sibling checkout `../phosh-toolkit`
(usually its `main`, not the pin) unless `PYTHONPATH` names another
copy, and skips `tests/test_ui.py` without a display.

## Tests in the shipped runtime

`scripts/check.sh` tests on Ubuntu's GTK 4.14, libadwaita 1.5 and Python
3.12; users get the GNOME 51 runtime. CI therefore runs the tests a second
time inside the built Flatpak, on x86_64 and aarch64: `runtime-tests:
require` in `.github/workflows/flatpak.yml`, and a failure fails *Flatpak
OK*. By hand, with the app installed from a build of the same commit:

```sh
toolkit/scripts/test-in-runtime.sh de.nexumia.Vestigia
```

How it works: [tests in the shipped
runtime](../../phosh-toolkit/docs/runtime-tests.md). What a test has to
observe here:

- `IN_FLATPAK` (`tests/conftest.py`) skips what needs something only the
  host has: `git` (the submodule's pin) and the downloaded GPX schema.
  On the host the same tests still fail when it is missing.
- `row.get_subtitle()` is the shown text in libadwaita 1.5 and the markup
  (`Robin&apos;s phone`) in 1.10. Compare text that may hold `'`, `&` or
  `<` through `shown_subtitle()` (`tests/ui.py`).

On 2027-01-01 in the cloud container (x86_64): 181 passed, 5 skipped. The
host has no access to `download.gnome.org` there, so that app was built
with the libshumate of the released 0.5.0 bundle (`base:` in a copy of
the manifest); aarch64 was not tried there.

Further checks, from 2026-11-16 in the cloud container:

- `reuse lint` needs reuse 4 or newer for `REUSE.toml`; Ubuntu 24.04's
  `reuse` 2.1 reports every file as unlicensed. A venv with
  `pip install reuse` (6.3.0) passes.
- Flatpak: `flatpak-builder --force-clean --disable-rofiles-fuse
  --install-deps-from=flathub --repo=<repo> <build-dir>
  de.nexumia.Vestigia.yml` (GNOME 51 SDK from Flathub; libshumate from
  `download.gnome.org`, protobuf-c from GitHub releases).
- Screenshots of the installed Flatpak with
  `../phosh-toolkit/scripts/screenshot.sh -- flatpak run de.nexumia.Vestigia`
  need `XDG_RUNTIME_DIR=/run/user/0` (created, mode 700) and a system
  bus (`mkdir -p /run/dbus && dbus-daemon --system --fork`), as the
  toolkit's screenshot doc says. Under Broadway, symbolic icons drawn
  with paths look blurry at status-page size, Adwaita's own
  `mark-location-symbolic` as well; screenshots from the source tree
  (host GTK) are sharp.
