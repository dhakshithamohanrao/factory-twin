"""Turns a passport into the internal `Machine`. Nothing else in the project reads AAS files."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from basyx.aas import model
from basyx.aas.adapter.json import AASToJsonEncoder, read_aas_json_file

from factory_twin.domain.models import Machine
from factory_twin.passports.build import CAPABILITY, OFFERED, SETUP, TIME_FACTOR, live_status


class InvalidPassport(ValueError):
    pass


def meanings(element: Any) -> set[str]:
    """All semantic IDs of an element. Names may differ between makers, these may not."""
    references = [element.semantic_id, *element.supplemental_semantic_id]
    return {key.value for r in references if r is not None for key in r.key}


def _inside(items: Iterable[Any], iri: str) -> list[Any]:
    return [item for item in items if iri in meanings(item)]


def _number(container: Any, iri: str) -> float | None:
    for properties in _inside(container.value, f"{CAPABILITY}/PropertySet/1/0"):
        for holder in _inside(properties.value, f"{CAPABILITY}/PropertyContainer/1/0"):
            for prop in _inside(holder.value, iri):
                return float(prop.value)
    return None


def load_machine(path: Path) -> Machine:
    with path.open(encoding="utf-8-sig") as f:
        objects = list(read_aas_json_file(f, failsafe=False))
    shells = [o for o in objects if isinstance(o, model.AssetAdministrationShell)]
    if len(shells) != 1 or not shells[0].id_short:
        raise InvalidPassport(f"{path.name} must contain one shell with a short name")
    skills: dict[str, float] = {}
    setups: set[float] = set()
    for submodel in (o for o in objects if isinstance(o, model.Submodel)):
        for group in _inside(submodel.submodel_element, f"{CAPABILITY}/CapabilitySet/1/0"):
            for container in _inside(group.value, f"{CAPABILITY}/CapabilityContainer/1/0"):
                for item in _inside(container.value, f"{CAPABILITY}/Capability/1/0"):
                    if not any(
                        OFFERED in meanings_of_qualifier(q) and q.value for q in item.qualifier
                    ):
                        continue  # required by the machine, not offered
                    skill = _skill(item)
                    skills[skill] = _number(container, TIME_FACTOR) or 1.0
                    setups.add(_number(container, SETUP) or 0.0)
    if not skills:
        raise InvalidPassport(f"{path.name} offers no capability")
    if len(setups) != 1:
        raise InvalidPassport(f"{path.name} has different setup times, which is not supported")
    return Machine(id=shells[0].id_short, capabilities=skills, setup_minutes=setups.pop())


def meanings_of_qualifier(qualifier: model.Qualifier) -> set[str]:
    return {k.value for k in qualifier.semantic_id.key} if qualifier.semantic_id else set()


def _skill(capability: Any) -> str:
    """The capability name used in orders is the last part of its semantic ID."""
    for iri in sorted(meanings(capability)):
        if "/capability/" in iri:
            return iri.rsplit("/", 1)[1]
    raise InvalidPassport(f"capability {capability.id_short} says no skill")


def load_machines(folder: Path) -> tuple[Machine, ...]:
    """All passports of a factory, M2 before M10."""

    def number(path: Path) -> tuple[int, str]:
        digits = re.search(r"\d+", path.stem)
        return (int(digits.group()) if digits else 0, path.stem)

    paths = sorted(folder.glob("*.json"), key=number)
    if not paths:
        raise InvalidPassport(f"there are no passports in {folder}")
    return tuple(load_machine(p) for p in paths)


def with_live_status(path: Path, values: Mapping[str, Any]) -> dict[str, Any]:
    """The passport as JSON, with the current state of the machine filled in."""
    passport: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    current = json.loads(json.dumps(live_status(path.stem, values), cls=AASToJsonEncoder))
    passport["submodels"] = [
        current if s["id"] == current["id"] else s for s in passport["submodels"]
    ]
    return passport
