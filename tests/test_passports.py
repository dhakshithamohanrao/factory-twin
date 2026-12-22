"""Passports are valid, complete, and the only source of machine data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from aas_compliance_tool import compliance_check_aasx, compliance_check_json
from aas_compliance_tool.state_manager import ComplianceToolStateManager, Status

from factory_twin.config import FactoryConfig, draw_orders
from factory_twin.domain import Machine
from factory_twin.passports.build import LARGE, M7, REFERENCE, as_machine, write_passport
from factory_twin.passports.repository import (
    InvalidPassport,
    load_machine,
    load_machines,
    with_live_status,
)
from factory_twin.planners.rules import Dispatching
from factory_twin.sim.engine import FactorySim
from factory_twin.twin.state import StateTracker

PASSPORTS = Path(__file__).parents[1] / "passports"

# The machine list that configs/reference.yaml contained before the passports replaced it.
OLD_YAML = (
    Machine(id="M1", setup_minutes=5, capabilities={"cutting": 1.0}),
    Machine(id="M2", setup_minutes=5, capabilities={"cutting": 1.25}),
    Machine(id="M3", setup_minutes=5, capabilities={"milling": 1.0}),
    Machine(id="M4", setup_minutes=5, capabilities={"milling": 1.25, "drilling": 1.0}),
    Machine(id="M5", setup_minutes=5, capabilities={"drilling": 1.0}),
    Machine(id="M6", setup_minutes=5, capabilities={"assembly": 1.0}),
)


@pytest.mark.parametrize("path", sorted(PASSPORTS.glob("*/*.*")), ids=lambda p: p.name)
def test_every_passport_passes_the_compliance_check(path: Path) -> None:
    manager = ComplianceToolStateManager()
    checker = compliance_check_json if path.suffix == ".json" else compliance_check_aasx
    checker.check_deserialization(str(path), manager)
    assert manager.status is Status.SUCCESS, [s.name for s in manager.steps]


def test_planning_is_the_same_as_with_the_old_yaml(reference: FactoryConfig) -> None:
    assert reference.machines == OLD_YAML
    orders = draw_orders(reference.orders, 1)
    plans = [
        Dispatching("edd").plan(StateTracker.replay(FactorySim(machines, orders).events).state)
        for machines in (reference.machines, OLD_YAML)
    ]
    assert plans[0] == plans[1]


def test_stored_passports_match_the_builder() -> None:
    assert load_machines(PASSPORTS / "large") == tuple(as_machine(s) for s in LARGE)
    assert load_machines(PASSPORTS / "reference") == tuple(as_machine(s) for s in REFERENCE)
    assert load_machines(PASSPORTS / "extra") == (as_machine(M7),)


def test_live_status_is_filled_in(tmp_path: Path) -> None:
    values = {"status": "down", "down_since": 120.0, "expected_up": 360.0}
    passport = with_live_status(PASSPORTS / "reference" / "M3.json", values)
    changed = tmp_path / "M3.json"
    changed.write_text(json.dumps(passport), encoding="utf-8")
    assert load_machine(changed) == OLD_YAML[2]  # still a valid passport
    live = next(s for s in passport["submodels"] if s["idShort"] == "LiveStatus")
    assert [e.get("value") for e in live["submodelElements"]] == ["down", "120.0", "360.0"]


def test_only_offered_capabilities_count(tmp_path: Path) -> None:
    write_passport(M7, tmp_path)
    path = tmp_path / "M7.json"
    text = path.read_text(encoding="utf-8")
    required = text.replace("CapabilityRoleQualifier/Offered", "CapabilityRoleQualifier/Required")
    assert required != text
    path.write_text(required, encoding="utf-8")
    with pytest.raises(InvalidPassport, match="offers no capability"):
        load_machine(path)
    with pytest.raises(InvalidPassport, match="no passports"):
        load_machines(tmp_path / "empty")
