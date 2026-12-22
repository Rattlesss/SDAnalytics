"""What a stranger sees first: the license, the README, and the docs that tell people how we work."""

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")

# Wording that describes how release notes are written must say what is done, not what is left out.
DOCS_FOR_OUTSIDERS = ["README.md", "AGENTS.md", ".github/pull_request_template.md"]
CONCEALMENT = re.compile(r"hide all|leave out all|no security items|security detail", re.IGNORECASE)


# The official text of the PolyForm Strict License 1.0.0 (https://polyformproject.org/licenses/strict/1.0.0).
# It is used word for word so it stays a recognized license: our own wishes go in LICENSE-ADDENDUM.md.
STRICT_SHA256 = "e2361f52ad5be22b937a6e983c824a534c5cffa454b6c34af2f8ce0c2cdf7c1a"
ADDENDUM = (
    (ROOT / "LICENSE-ADDENDUM.md").read_text(encoding="utf-8")
    if (ROOT / "LICENSE-ADDENDUM.md").exists()
    else ""
)


def test_the_license_is_the_unmodified_polyform_strict_text():
    assert hashlib.sha256((ROOT / "LICENSE").read_bytes()).hexdigest() == STRICT_SHA256


def test_the_addendum_is_part_of_the_license_terms_and_wins_a_conflict():
    lowered = ADDENDUM.lower()
    assert "polyform strict license 1.0.0" in lowered
    assert "additional terms" in lowered
    assert "controls" in lowered  # on a conflict the addendum controls
    assert "severab" in lowered or "unenforceable" in lowered


def test_the_addendum_forbids_running_it_for_anyone_else():
    lowered = ADDENDUM.lower()
    for phrase in ("discord", "host", "other people", "service"):
        assert phrase in lowered, f"addendum should address: {phrase}"


def test_the_addendum_forbids_training_models_on_the_code():
    lowered = ADDENDUM.lower()
    assert "machine-learning" in lowered
    assert "train" in lowered


def test_the_addendum_covers_forks_and_asks_for_written_permission():
    lowered = ADDENDUM.lower()
    assert "fork" in lowered
    assert "written permission" in lowered


def test_the_addendum_names_the_owner_and_year():
    assert re.search(r"Copyright \(c\) 20\d\d \S+", ADDENDUM)


def test_the_addendum_leaves_the_owner_and_the_law_alone():
    lowered = ADDENDUM.lower()
    assert "licensor" in lowered and "own use" in lowered
    assert "fair use" in lowered


def test_the_readme_links_to_the_license_and_the_privacy_page():
    assert "(LICENSE)" in README
    assert "(LICENSE-ADDENDUM.md)" in README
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


def test_the_readme_explains_who_maintains_it_and_how_ai_is_used():
    body = " ".join(README.split("## About the maintainer and AI use")[-1].split("\n## ")[0].split())
    assert "## About the maintainer and AI use" in README
    assert "IT automation assistant" in body
    assert "aid" in body and "not a replacement" in body
    assert "reviewed by the maintainer before" in body
    assert "Claude Code" in body  # AI use is stated openly


def test_the_ai_note_is_stated_once():
    assert README.count("Claude Code") == 1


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


def test_the_addendum_says_honestly_who_drafted_it():
    last = ADDENDUM.strip().splitlines()[-1]
    assert "drafted by the maintainer with AI assistance" in last
    assert "not been reviewed by a lawyer" in last
