"""What a stranger sees first: the license, the README, and the docs that tell people how we work."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")
LICENSE = (ROOT / "LICENSE").read_text(encoding="utf-8") if (ROOT / "LICENSE").exists() else ""

# Wording that describes how release notes are written must say what is done, not what is left out.
DOCS_FOR_OUTSIDERS = ["README.md", "AGENTS.md", ".github/pull_request_template.md"]
CONCEALMENT = re.compile(r"hide all|leave out all|no security items|security detail", re.IGNORECASE)


def test_there_is_a_license_and_it_says_all_rights_are_reserved():
    assert "All rights reserved" in LICENSE


def test_the_license_names_what_is_not_allowed():
    lowered = LICENSE.lower()
    for action in ("copy", "fork", "modify", "run", "distribute", "commercial", "machine-learning"):
        assert action in lowered, f"LICENSE should say something about: {action}"


def test_the_license_allows_what_github_itself_requires():
    assert "Terms of Service" in LICENSE  # public repos can always be viewed and forked on GitHub


def test_the_license_has_a_year_and_an_owner():
    assert re.search(r"Copyright \(c\) 20\d\d \S+", LICENSE)


def test_the_readme_links_to_the_license_and_the_privacy_page():
    assert "(LICENSE)" in README
    assert "(PRIVACY.md)" in README


def test_the_readme_has_the_sections_a_visitor_looks_for():
    headings = {line.lstrip("# ").strip() for line in README.splitlines() if line.startswith("#")}
    for wanted in (
        "What it does",
        "How it works",
        "Privacy by design",
        "Quality",
        "Run it locally",
        "Status",
    ):
        assert wanted in headings, f"README needs a '{wanted}' section"


def test_the_readme_has_no_leftovers_from_the_first_plan():
    assert "Supabase" not in README
    assert "Streamlit" not in README
    assert "DEV NOTE" not in README


def test_the_readme_stays_short_enough_to_read():
    assert len(README.splitlines()) <= 140


def test_docs_for_outsiders_do_not_describe_hiding_things():
    for name in DOCS_FOR_OUTSIDERS:
        found = CONCEALMENT.findall((ROOT / name).read_text(encoding="utf-8"))
        assert not found, f"{name} uses wording about hiding: {found}"
