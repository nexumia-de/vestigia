"""The tests run against the phosh-toolkit that PYTHONPATH names (the
commit the Flatpak manifest pins, from scripts/check.sh), not against a
sibling checkout."""
import os
from pathlib import Path

import phosh_toolkit
import pytest


def test_pythonpath_wins_over_the_sibling_checkout():
    named = [Path(entry) / "phosh_toolkit"
             for entry in os.environ.get("PYTHONPATH", "").split(os.pathsep)
             if entry and (Path(entry) / "phosh_toolkit").is_dir()]
    if not named:
        pytest.skip("PYTHONPATH names no phosh_toolkit")
    assert Path(phosh_toolkit.__file__).resolve().parent == named[0].resolve()
