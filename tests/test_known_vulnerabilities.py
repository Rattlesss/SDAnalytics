"""Guards for the dependency-audit exception in the Makefile.

`make security` ignores ONE known vulnerability, GHSA-rr9w-vmjp-9cg9 in Pillow: a crafted TIFF can
crash code that uses ImageMath's integer divide or modulo. We are not affected, and these tests keep
it that way. If one fails, the exception no longer holds: remove the ignore (once Pillow has a fix)
or fix the code, don't just edit the test.
"""

from __future__ import annotations

import re
from pathlib import Path

from feedback_pipeline.bot import images

ROOT = Path(__file__).resolve().parent.parent
IGNORED = "GHSA-rr9w-vmjp-9cg9"


def test_the_bot_never_uses_imagemath():
    users = [str(p) for p in (ROOT / "src").rglob("*.py") if "ImageMath" in p.read_text()]
    assert users == []


def test_tiff_uploads_are_refused():
    assert "TIFF" not in images.INPUT_FORMATS


def test_the_audit_ignores_exactly_this_one_vulnerability():
    makefile = (ROOT / "Makefile").read_text()
    assert set(re.findall(r"--ignore-vuln\s+(\S+)", makefile)) == {IGNORED}
