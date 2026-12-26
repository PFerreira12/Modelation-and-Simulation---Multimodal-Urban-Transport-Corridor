"""Checks that the documentation still matches the settings and the files of the repository."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
PAGES = [REPO_ROOT / "README_EN.md", *sorted((REPO_ROOT / "docs").glob("*.md"))]


def _odd_parameters() -> dict[str, str]:
    """Rows of the parameter table in docs/ODD.md: setting -> value."""
    text = (REPO_ROOT / "docs" / "ODD.md").read_text(encoding="utf-8")
    return dict(re.findall(r"^\| `(\w+\.\w+)` \| (\S+) \|", text, flags=re.MULTILINE))


@pytest.mark.parametrize("section", ["detection", "safety", "conditional"])
def test_odd_lists_every_policy_setting_with_its_default(section: str) -> None:
    scenarios = yaml.safe_load((REPO_ROOT / "config" / "scenarios.yaml").read_text("utf-8"))
    documented = {
        name: yaml.safe_load(value)
        for name, value in _odd_parameters().items()
        if name.startswith(f"{section}.")
    }
    assert documented == {f"{section}.{key}": value for key, value in scenarios[section].items()}


def test_requirements_have_the_versions_of_the_conda_environment() -> None:
    environment = (REPO_ROOT / "environment.yml").read_text(encoding="utf-8")
    requirements = (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8")
    pins = re.findall(r"^\s*- (\S+==\S+)$", environment, flags=re.MULTILINE)
    assert pins
    assert re.findall(r"^(\S+==\S+)$", requirements, flags=re.MULTILINE) == pins


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_links_to_repository_files_exist(page: Path) -> None:
    links = re.findall(r"\]\((?!https?://)([^)#]+)", page.read_text(encoding="utf-8"))
    missing = [link for link in links if not (page.parent / link).exists()]
    assert not missing
