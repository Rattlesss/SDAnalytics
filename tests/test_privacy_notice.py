"""The privacy page says which law each part answers to, and has what the laws ask a notice to contain."""

import re
from pathlib import Path

PAGE = (Path(__file__).resolve().parent.parent / "PRIVACY.md").read_text(encoding="utf-8")
SECTIONS = re.split(r"^## ", PAGE, flags=re.MULTILINE)[1:]  # everything after the first "## "


def section(title: str) -> str:
    return next(s for s in SECTIONS if s.startswith(title))


def law_line(body: str) -> str:
    lines = body.splitlines()
    return lines[2] if len(lines) > 2 and lines[1] == "" else ""


def test_the_page_has_an_effective_date():
    assert re.search(r"^\*\*Effective:\*\* [A-Z][a-z]+ \d{1,2}, 20\d\d$", PAGE, flags=re.MULTILINE)


def test_every_section_starts_with_the_law_it_answers_to():
    for body in SECTIONS:
        title = body.splitlines()[0]
        line = law_line(body)
        assert line.startswith("*Law: ") and line.endswith("*"), f"'{title}' needs a '*Law: ...*' line"


def test_each_law_line_names_the_eu_uk_and_california_where_they_apply():
    for title in ("Who is responsible", "What it keeps", "Why, and on what basis", "How long"):
        line = law_line(section(title))
        assert "GDPR" in line and "UK GDPR" in line, title
        assert "Cal." in line, title


def test_the_rights_section_cites_each_right_and_the_deadline():
    line = law_line(section("Your rights"))
    for article in ("Art. 12(3)", "Art. 15", "Art. 16", "Art. 17", "Art. 18", "Art. 21", "Art. 77"):
        assert article in line, article
    assert "1798.105" in line and "1798.130" in line


def test_the_page_explains_why_portability_does_not_apply():
    assert "Art. 20" in section("Your rights")


def test_the_uk_is_covered_by_name_with_its_regulator():
    page = " ".join(PAGE.split())
    assert "Data Protection Act 2018" in page
    assert "ICO" in page and "ico.org.uk" in page


def test_the_children_section_cites_the_us_uk_and_eu_rules():
    body = section("Children")
    assert "15 U.S.C." in body and "Art. 8" in body and "s.9" in body


def test_there_is_a_california_section_with_the_notice_items_calOPPA_asks_for():
    body = " ".join(section("For California residents").split())
    assert "22575" in body and "1798.140" in body
    assert "Do Not Track" in body
    assert "do not sell or share" in body.lower()


def test_the_page_says_how_changes_are_announced_and_dated():
    body = " ".join(section("Changes").split())
    assert "effective date" in body.lower()
    assert "22575" in body


def test_the_page_still_says_it_is_not_legal_advice_and_does_not_claim_compliance():
    assert "not legal advice" in PAGE
    assert "fully compliant" not in PAGE.lower()


def test_the_page_names_the_maintainer_as_the_data_controller_and_ties_collection_to_necessity():
    body = " ".join(section("Who is responsible").split())
    assert "acts as the Data Controller" in body
    assert "determining how and why personal data is processed" in body
    assert "only collected when necessary" in body


def test_a_blank_line_separates_each_law_line_from_the_text_so_it_renders_on_its_own():
    for body in SECTIONS:
        lines = body.splitlines()
        assert len(lines) < 4 or lines[3] == "", f"'{lines[0]}': the law line runs into the next paragraph"


def test_the_contact_is_stated_as_a_working_address_not_a_placeholder():
    assert "privacy@rattles.dev" in PAGE
    assert "placeholder" not in PAGE.lower()
