"""Signal-control policies and the registry used by the CLI."""

from __future__ import annotations

from src.model.config import ConfigError, ScenarioConfig
from src.model.policies.base import Policy
from src.model.policies.bus_priority import BusPriorityPolicy
from src.model.policies.competition import RULES
from src.model.policies.conditional import ConditionalBusPriorityPolicy
from src.model.policies.fixed import FixedPolicy

POLICY_NAMES: tuple[str, ...] = ("fixed", "bus_priority", "conditional")


def build_policy(name: str, scenario: ScenarioConfig) -> Policy:
    """Create the policy registered under ``name``.

    Args:
        name: One of ``POLICY_NAMES``.
        scenario: Scenario configuration holding the policy parameters.

    Returns:
        A new policy instance.

    Raises:
        ConfigError: If the policy or the S2 competition rule is unknown.
    """
    if name == "fixed":
        return FixedPolicy()
    if name == "bus_priority":
        return BusPriorityPolicy(scenario.detection)
    if name == "conditional":
        rule_name = scenario.conditional.competition
        if rule_name not in RULES:
            raise ConfigError(f"Unknown competition rule {rule_name!r}; use one of {list(RULES)}.")
        return ConditionalBusPriorityPolicy(
            scenario.detection, scenario.conditional, RULES[rule_name]
        )
    raise ConfigError(f"Unknown policy {name!r}; expected one of {POLICY_NAMES}.")
