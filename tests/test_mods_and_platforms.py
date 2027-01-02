"""Platform order and unsupported flags, and the yes/no "have you used mods?" answer."""

from __future__ import annotations

import psycopg
import pytest

from feedback_pipeline.bot import repository as repo


def test_platforms_have_a_set_order_with_other_last(db):
    rows = db.execute("SELECT name, supported FROM platforms WHERE active ORDER BY position, id").fetchall()
    assert rows == [
        ("Windows", True),
        ("Steam Deck", True),
        ("Linux", False),
        ("macOS", False),
        ("Other", True),
    ]


def _report(db, **extra):
    fields = {"kind": "bug", "title": "t", "description": "d", **extra}
    return db.execute(
        f"INSERT INTO reports ({', '.join(fields)}) VALUES ({', '.join(['%s'] * len(fields))}) RETURNING id",
        tuple(fields.values()),
    ).fetchone()[0]


def test_a_bug_can_say_yes_or_no_to_mods_and_may_leave_it_empty_in_the_database(db):
    for answer in (True, False, None):
        rid = _report(db, used_mods=answer)
        assert db.execute("SELECT used_mods FROM reports WHERE id = %s", (rid,)).fetchone()[0] is answer


def test_a_suggestion_cannot_carry_a_mods_answer(db):
    with pytest.raises(psycopg.errors.CheckViolation), db.transaction():
        _report(db, kind="suggestion", used_mods=True)


def test_the_dashboard_can_filter_by_mods(db):
    rid = _report(db, used_mods=True, status="triaged")  # the dashboard only shows approved reports
    columns = [c.name for c in db.execute("SELECT * FROM dashboard_reports LIMIT 0").description]
    assert "used_mods" in columns
    assert db.execute("SELECT used_mods FROM dashboard_reports WHERE id = %s", (rid,)).fetchone()[0] is True


async def test_mods_are_saved_and_come_back_on_the_card_data(aconn):
    ref = await repo.load_reference_data(aconn)
    bug = repo.NewReport(
        title="t",
        description="d",
        bug_type_id=ref.bug_types[0].id,
        system_id=ref.systems[0].id,
        used_mods=True,
    )
    rid = await repo.create_report(aconn, 42, bug)
    (saved,) = await (await aconn.execute("SELECT used_mods FROM reports WHERE id = %s", (rid,))).fetchone()
    assert saved is True


async def test_platforms_load_in_that_order_and_know_which_are_unsupported(aconn):
    ref = await repo.load_reference_data(aconn)
    assert [(p.name, p.supported) for p in ref.platforms] == [
        ("Windows", True),
        ("Steam Deck", True),
        ("Linux", False),
        ("macOS", False),
        ("Other", True),
    ]
    assert [o.name for o in ref.used_mods] == ["Yes", "No"]
