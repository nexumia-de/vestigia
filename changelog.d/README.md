# Changelog fragments

Every pull request that changes something users notice adds one file
here: `<slug>.<type>.md` with one sentence for users (at most 120
characters; the check *Changelog* fails longer ones), in English, e.g.
`day-view.feature.md`. Types: `feature` (new), `improvement`
(better), `fix` (repaired). Blank lines separate several entries in one
file.

The release pull request collects them into the `<release>` of
`data/de.nexumia.Vestigia.metainfo.xml`, which GNOME Software, What's
New, the About dialog and the GitHub release show, and deletes them. Changes that
users do not notice (docs, tests, CI) need no fragment; the pull request
then gets the label `no-changelog` if the check asks for one. Details:
the toolkit's `docs/releases.md`.
