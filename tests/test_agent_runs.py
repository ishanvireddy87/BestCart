"""Each whole-run scenario must agree with the pricing engine."""

import pytest

from agent_scenarios import SCENARIOS


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_scenario(name: str) -> None:
    SCENARIOS[name]()
