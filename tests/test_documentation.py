"""Checks that the documentation still matches the settings and the files of the repository."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from src.model.config import RANGES
from src.model.policies.competition import RULES

REPO_ROOT = Path(__file__).resolve().parents[1]
ODD = REPO_ROOT / "docs" / "ODD.md"
GUIDE = REPO_ROOT / "docs" / "GUIDE_FOR_PEDRO.md"
PAGES = [REPO_ROOT / "README_EN.md", *sorted((REPO_ROOT / "docs").glob("*.md"))]


def _settings(*sections: str) -> dict[str, Any]:
    """Settings of config/scenarios.yaml as ``{"section.setting": value}``."""
    scenarios = yaml.safe_load((REPO_ROOT / "config" / "scenarios.yaml").read_text("utf-8"))
    settings: dict[str, Any] = {}
    for section in sections:
        for key, value in scenarios[section].items():
            if section == "demand":
                settings |= {f"demand.{key}.{name}": item for name, item in value.items()}
            else:
                settings[f"{section}.{key}"] = value
    return settings


def _parameter_table(page: Path) -> dict[str, list[str]]:
    """Rows of the parameter table of a page: setting -> the other cells."""
    text = page.read_text(encoding="utf-8")
    rows = re.findall(r"^\| `(\w+(?:\.\w+)+)` \| (.+) \|$", text, flags=re.MULTILINE)
    return {name: [cell.strip() for cell in cells.split("|")] for name, cells in rows}


def test_odd_lists_every_policy_setting_with_its_value() -> None:
    table = _parameter_table(ODD)
    values = {name: yaml.safe_load(cells[0]) for name, cells in table.items()}
    assert values == _settings("detection", "safety", "conditional")


def test_guide_lists_every_setting_with_its_value_and_accepted_range() -> None:
    table = _parameter_table(GUIDE)
    values = {name: yaml.safe_load(cells[0]) for name, cells in table.items()}
    assert values == _settings("demand", "detection", "safety", "conditional", "queue")
    for name, cells in table.items():
        section, setting = name.split(".")[0], name.split(".")[-1]
        if setting == "competition":
            assert set(cells[2].split(", ")) == set(RULES)
        elif isinstance(values[name], bool) and section != "demand":
            assert cells[2] == "true, false"
        else:
            low, high = cells[2].split(" to ")
            assert (float(low), float(high)) == RANGES[section][setting], name


def test_values_in_the_text_of_the_guide_are_the_settings() -> None:
    text = GUIDE.read_text(encoding="utf-8")
    mentioned = re.findall(r"`(\w+\.\w+)`, now (\w+)", text)
    settings = _settings("detection", "safety", "conditional")
    assert len(mentioned) == 6
    assert all(settings[name] == yaml.safe_load(value) for name, value in mentioned)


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
