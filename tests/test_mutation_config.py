"""`make mutate` must keep working: its settings may only name things that exist, and nothing is exempt.

Mutation testing changes the code a little (flips a comparison, drops a line) and re-runs the tests:
a test suite that still passes has a gap. See AGENTS.md for how and when to run it.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["mutmut"]


def test_it_uses_the_current_setting_names_not_the_deprecated_ones():
    assert not {"paths_to_mutate", "tests_dir"} & CONFIG.keys()
    assert CONFIG["source_paths"] and CONFIG["only_mutate"] and CONFIG["pytest_add_cli_args_test_selection"]


def test_every_module_to_mutate_exists_and_is_inside_the_source_paths():
    for module in CONFIG["only_mutate"]:
        assert (ROOT / module).is_file(), module
        assert any(module.startswith(source) for source in CONFIG["source_paths"]), module


def test_every_selected_test_file_and_copied_file_exists():
    for name in [*CONFIG["pytest_add_cli_args_test_selection"], *CONFIG["also_copy"]]:
        assert (ROOT / name).exists(), name


def test_every_module_has_a_selected_test_that_actually_uses_it():
    selected = [(ROOT / name).read_text() for name in CONFIG["pytest_add_cli_args_test_selection"]]
    for module in CONFIG["only_mutate"]:
        stem = Path(module).stem
        assert any(stem in text for text in selected), f"no selected test mentions {stem}"


def test_the_copy_has_what_the_tests_need_to_find_the_package_and_the_real_files():
    # pytest.ini sets `pythonpath = src`; without it the copied tests can't import the code.
    assert {"pytest.ini", "db/", "CHANGELOG-DISCORD.md"} <= set(CONFIG["also_copy"])


def test_nothing_is_exempt_from_mutation():
    assert not CONFIG.get("do_not_mutate") and not CONFIG.get("do_not_mutate_patterns")
    for path in (ROOT / "src").rglob("*.py"):
        assert "no mutate" not in path.read_text(), f"{path.name} opts a line out of mutation testing"


def test_the_make_target_runs_it_for_everything_or_for_one_module():
    makefile = (ROOT / "Makefile").read_text()
    assert "mutate:" in makefile and "mutmut run" in makefile and "MODULE" in makefile
    assert "make mutate" in (ROOT / "AGENTS.md").read_text()
