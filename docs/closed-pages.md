---
type: Concept
title: Closed pages are freed
description: How Vestigia's closed pages and dialogs leave memory, what a new page or widget has to observe, and what the test shows.
tags: [memory, navigation, gtk, pygobject]
resource: ../vestigia/window.py
generated: { by: claude-code/2.1.332, at: 2026-12-23T15:35:00Z }
sources:
  - id: issue-96
    resource: https://github.com/nexumia-de/vestigia/issues/96
    title: Vestigia, free closed pages and dialogs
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

# For a new page

* A late answer (`tasks.run`, a timer, a toast's Undo) checks
  `closing.closed(self)` before it touches the page.
* A sign-in that still runs when Sign Out's Undo brings the old account
  back is dropped: its page is closed.
* Tracking settings changed just before the preferences close are still
  sent: the timer holds the settings page until then.
* Add the page to `tests/test_closed_pages_ui.py`. That test does not
  show the memory of a phone, nor the GTK of the GNOME runtime (it ran
  with GTK 4.14.5 and libadwaita 1.5.0).

[^issue-96]: nexumia-de/vestigia#96.
