---
type: Concept
title: Closed pages and windows are freed
description: How Vestigia's closed pages, dialogs and windows leave memory, what a new page or widget has to observe, and what the test shows.
tags: [memory, navigation, gtk, pygobject]
resource: ../vestigia/window.py
generated: { by: claude-code/2.1.332, at: 2026-12-23T20:15:00Z }
sources:
  - id: issue-96
    resource: https://github.com/nexumia-de/vestigia/issues/96
    title: Vestigia, free closed pages and dialogs
  - id: issue-99
    resource: https://github.com/nexumia-de/vestigia/issues/99
    title: Vestigia, a closed window stays in memory while the app runs on
---

Why a closed page would stay in memory for good, and how
`phosh_toolkit.closing` frees it:
[closed pages](../../phosh-toolkit/docs/closed-pages.md) in phosh-toolkit.
Before, every page and dialog of Vestigia stayed, except the About
dialog.[^issue-96]

# How they go

* **Pages and dialogs**: the window's `closer` empties what is popped or
  closed. Sign Out and the sign-in replace pages through
  `closer.replace()`, never `nav.replace()`, which would keep them.
* **Widgets inside a page** (`MapView`, `DayBar`, `Sidebar`,
  `StateStack`, `CertificateGroup`, `TrackingPage`) connect their own
  children with `widgets.weakly()`; with a plain method they hold
  themselves, and the page with them.
* **The history page** disconnects from the tracker, which outlives it,
  and stops the map's own location once it is out of the window.
  `window.history` is `None` while the setup shows.

# Closed windows

While it tracks, the app runs on without a window. Each window opened and
closed meanwhile stayed with its pages, about 6 MB each (12 windows over
the demo day with the statistics opened: 401 MB, now 338 MB and level
from the fourth on; measured on 2026-12-23 on Ubuntu 24.04, not on a
phone).[^issue-99] `closer.free_window()` empties a window once it is
closed. The account and the tracker outlive it:

* **The tracker** forgets the window that started it (`forget_window()`).
  A source started later, after new settings, asks the portal without a
  parent, as after a start at login.
* **A sign-in** that still runs counts: `SetupPage.waiting` keeps the page
  until the answer came. It is dropped when it needs a two-factor code,
  which nobody can enter any more, or when the next window has signed in
  meanwhile. A next window opened before the answer keeps showing the
  setup, although the account is saved.
* **A rejected key** is left to the next window: it asks the server
  itself and says why it wants a new key. The late answer could take away
  a key saved meanwhile. The e-mail address of the account is kept.
* **A declined visit** waits for its Undo toast; the toast goes with the
  window, and the visit is sent then.
* **An exported day** is saved; its toast has nowhere to show.

`Window.toast()`, `toast_with_undo()`, `connected()` and `key_rejected()`
may be called on a closed window; its other widgets are gone.

# For a new page

* A late answer (`tasks.run`, a timer, a toast's Undo) checks
  `closing.closed(self)` before it touches the page.
* A sign-in that still runs when Sign Out's Undo brings the old account
  back is dropped: its page is closed.
* Tracking settings changed just before the preferences close are still
  sent: the timer holds the settings page until then.
* An answer that the window waits for asks `closing.closed(self.window)`
  before it touches the window; what it saves is still saved.
* Add the page to `tests/test_closed_pages_ui.py` and
  `tests/test_closed_windows_ui.py`. These tests do not show the memory of
  a phone, nor the GTK of the GNOME runtime (they ran with GTK 4.14.5 and
  libadwaita 1.5.0).

[^issue-96]: nexumia-de/vestigia#96.
[^issue-99]: nexumia-de/vestigia#99.
