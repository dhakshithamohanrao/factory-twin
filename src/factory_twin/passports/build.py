"""Creates machine passports as Asset Administration Shells, with the official IDTA templates.

Run `factory-twin passports` to write them again. All makers and serial numbers are invented.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from basyx.aas import model
from basyx.aas.adapter import aasx
from basyx.aas.adapter.json import write_aas_json_file
from pyecma376_2 import OPCCoreProperties  # type: ignore[attr-defined]

from factory_twin.domain.models import Frozen, Machine

BASE = "https://example.com/factory-twin"
CAPABILITY = "https://admin-shell.io/idta/CapabilityDescription"
SERIES = "https://admin-shell.io/idta/TimeSeries"
TIME_FACTOR, SETUP = f"{BASE}/property/TimeFactor", f"{BASE}/property/SetupMinutes"
LIVE = f"{BASE}/submodel/LiveStatus/1/0"
OFFERED = f"{CAPABILITY}/CapabilityRoleQualifier/Offered/1/0"

Element = model.SubmodelElement


class MachineSpec(Frozen):
    """What a person fills in for a new machine."""

    id: str
    product: str
    maker: str
    town: str
    capabilities: dict[str, float]
    setup_minutes: float = 5


def reference(iri: str) -> model.ExternalReference:
    return model.ExternalReference((model.Key(model.KeyTypes.GLOBAL_REFERENCE, iri),))


def text(id_short: str, iri: str, value: str) -> model.Property:
    return model.Property(id_short, str, value, semantic_id=reference(iri))


def translated(id_short: str, iri: str, en: str, de: str | None = None) -> Element:
    value = model.MultiLanguageTextType({"en": en, "de": de or en})
    return model.MultiLanguageProperty(id_short, value, semantic_id=reference(iri))


def group(id_short: str, iri: str, items: Iterable[Element]) -> model.SubmodelElementCollection:
    return model.SubmodelElementCollection(id_short, items, semantic_id=reference(iri))


def nameplate(spec: MachineSpec) -> model.Submodel:
    """IDTA 02006, version 3.0."""
    address = group(
        "AddressInformation",
        "https://admin-shell.io/zvei/nameplate/1/0/ContactInformations/AddressInformation",
        [
            translated("Street", "0173-1#02-AAO128#002", "Musterstrasse 1", "Musterstraße 1"),
            translated("Zipcode", "0173-1#02-AAO129#002", "00000"),
            translated("CityTown", "0173-1#02-AAO132#002", spec.town),
            translated("NationalCode", "0173-1#02-AAO134#002", "DE"),
        ],
    )
    product = f"FT-{spec.id}"
    return model.Submodel(
        f"{BASE}/{spec.id}/nameplate",
        [
            model.Property(
                "URIOfTheProduct",
                model.datatypes.AnyURI,
                model.datatypes.AnyURI(f"{BASE}/product/{product}"),
                semantic_id=reference("0112/2///61987#ABN590#002"),
            ),
            translated("ManufacturerName", "0112/2///61987#ABA565#009", spec.maker),
            translated("ManufacturerProductDesignation", "0112/2///61987#ABA567#009", spec.product),
            address,
            text("OrderCodeOfManufacturer", "0112/2///61987#ABA950#008", product),
            text("SerialNumber", "0112/2///61987#ABA951#009", f"INVENTED-{spec.id}-0001"),
        ],
        id_short="Nameplate",
        description=model.MultiLanguageTextType(
            {"en": "Invented example data", "de": "Erfundene Beispieldaten"}
        ),
        semantic_id=reference("https://admin-shell.io/idta/nameplate/3/0/Nameplate"),
    )


def capabilities(spec: MachineSpec) -> model.Submodel:
    """IDTA 02020, version 1.0. One container for each skill that the machine offers."""

    def number(name: str, iri: str, value: float) -> Element:
        prop = model.Property(
            name,
            model.datatypes.Double,
            float(value),
            semantic_id=reference(
                "https://admin-shell.io/idta/CapabilityPropertyType/Property/1/0"
            ),
            supplemental_semantic_id=[reference(iri)],
        )
        return group(f"{name}Container", f"{CAPABILITY}/PropertyContainer/1/0", [prop])

    containers = []
    for skill, factor in spec.capabilities.items():
        name = skill.capitalize()
        offered = model.Qualifier("Offered", bool, True, semantic_id=reference(OFFERED))
        capability = model.Capability(
            name,
            semantic_id=reference(f"{CAPABILITY}/Capability/1/0"),
            supplemental_semantic_id=[reference(f"{BASE}/capability/{skill}")],
            qualifier=[offered],
        )
        properties = group(
            "PropertySet",
            f"{CAPABILITY}/PropertySet/1/0",
            [
                number("TimeFactor", TIME_FACTOR, factor),
                number("SetupMinutes", SETUP, spec.setup_minutes),
            ],
        )
        containers.append(
            group(
                f"{name}Container",
                f"{CAPABILITY}/CapabilityContainer/1/0",
                [capability, properties],
            )
        )
    return model.Submodel(
        f"{BASE}/{spec.id}/capabilities",
        [group("CapabilitySet", f"{CAPABILITY}/CapabilitySet/1/0", containers)],
        id_short="CapabilityDescription",
        semantic_id=reference(
            "https://admin-shell.io/idta/SubmodelTemplate/CapabilityDescription/1/0"
        ),
    )


def history(spec: MachineSpec) -> model.Submodel:
    """IDTA 02008, version 1.1. The records stay in the database, and the passport links there."""
    record = group(
        "Record",
        f"{SERIES}/Record/1/1",
        [
            model.Property(
                "Time",
                model.datatypes.Long,
                semantic_id=reference(f"{SERIES}/RelativePointInTime/1/1"),
            ),
            model.Property(
                "RepairMinutes",
                model.datatypes.Double,
                semantic_id=reference(f"{BASE}/property/RepairMinutes"),
            ),
            model.Property(
                "AnnouncedMinutes",
                model.datatypes.Double,
                semantic_id=reference(f"{BASE}/property/AnnouncedMinutes"),
            ),
        ],
    )
    metadata = group(
        "Metadata",
        f"{SERIES}/Metadata/1/1",
        [
            translated("Name", f"{SERIES}/Metadata/Name/1/1", "Failures and repairs",
                       "Ausfälle und Reparaturen"),
            record,
        ],
    )  # fmt: skip
    link = group(
        "LinkedSegment",
        f"{SERIES}/Segments/LinkedSegment/1/1",
        [
            text("Endpoint", f"{SERIES}/Endpoint/1/1", "/api"),
            text("Query", f"{SERIES}/Query/1/1", f"machines/{spec.id}/history"),
        ],
    )
    return model.Submodel(
        f"{BASE}/{spec.id}/history",
        [metadata, group("Segments", f"{SERIES}/Segments/1/1", [link])],
        id_short="TimeSeries",
        semantic_id=reference(f"{SERIES}/1/1"),
    )


def live_status(machine_id: str, values: Mapping[str, Any] | None = None) -> model.Submodel:
    """Our own small submodel. The twin fills it in, and the stored file says "unknown"."""
    values = values or {}
    items: list[Element] = [
        text("State", f"{LIVE}/State", str(values.get("status", "unknown"))),
    ]
    for name, key in (("DownSince", "down_since"), ("ExpectedUp", "expected_up")):
        items.append(
            model.Property(
                name,
                model.datatypes.Double,
                values.get(key),
                semantic_id=reference(f"{LIVE}/{name}"),
                description=model.MultiLanguageTextType({"en": "Minutes since the shift began"}),
            )
        )
    return model.Submodel(
        f"{BASE}/{machine_id}/live-status",
        items,
        id_short="LiveStatus",
        semantic_id=reference(LIVE),
    )


def build_passport(spec: MachineSpec) -> model.DictIdentifiableStore[model.Identifiable]:
    submodels = [nameplate(spec), capabilities(spec), history(spec), live_status(spec.id)]
    shell = model.AssetAdministrationShell(
        model.AssetInformation(model.AssetKind.INSTANCE, global_asset_id=f"{BASE}/{spec.id}/asset"),
        f"{BASE}/{spec.id}/shell",
        id_short=spec.id,
        submodel={model.ModelReference.from_referable(s) for s in submodels},
    )
    return model.DictIdentifiableStore([shell, *submodels])


def write_passport(spec: MachineSpec, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    store = build_passport(spec)
    with (folder / f"{spec.id}.json").open("w", encoding="utf-8", newline="\n") as f:
        write_aas_json_file(f, store, indent=1, ensure_ascii=False)
        f.write("\n")
    files = aasx.DictSupplementaryFileContainer()  # type: ignore[no-untyped-call]
    with aasx.AASXWriter(str(folder / f"{spec.id}.aasx")) as writer:
        writer.write_aas(f"{BASE}/{spec.id}/shell", store, files,
                         write_json=True)  # fmt: skip
        properties = OPCCoreProperties()  # type: ignore[no-untyped-call]
        properties.creator = "Factory twin"
        properties.title = f"Passport of {spec.id}"
        writer.write_core_properties(properties)


def _spec(id_: str, product: str, **skills: float) -> MachineSpec:
    makers = {"S": ("Beispiel Säge GmbH", "Musterstadt"), "F": ("Muster Fräs AG", "Beispielhausen")}
    maker, town = makers.get(product[0], ("Muster Montage GmbH", "Musterstadt"))
    return MachineSpec(id=id_, product=product, maker=maker, town=town, capabilities=skills)


REFERENCE = [
    _spec("M1", "Saw S100", cutting=1.0),
    _spec("M2", "Saw S80", cutting=1.25),
    _spec("M3", "Fast mill F300", milling=1.0),
    _spec("M4", "Flexible mill and drill F200", milling=1.25, drilling=1.0),
    _spec("M5", "Drill B100", drilling=1.0),
    _spec("M6", "Assembly cell A1", assembly=1.0),
]
M7 = _spec("M7", "Assembly cell A2", assembly=1.0)
LARGE = [
    *REFERENCE,
    M7,
    _spec("M8", "Saw S100", cutting=1.0),
    _spec("M9", "Saw S80", cutting=1.25),
    _spec("M10", "Fast mill F300", milling=1.0),
    _spec("M11", "Fast mill F300", milling=1.0),
    _spec("M12", "Flexible mill and drill F200", milling=1.25, drilling=1.0),
    _spec("M13", "Drill B100", drilling=1.0),
    _spec("M14", "Drill B80", drilling=1.25),
    _spec("M15", "Assembly cell A0", assembly=1.25),
]


def write_all(folder: Path) -> None:
    for name, specs in {"reference": REFERENCE, "large": LARGE, "extra": [M7]}.items():
        for spec in specs:
            write_passport(spec, folder / name)


def as_machine(spec: MachineSpec) -> Machine:
    return Machine(id=spec.id, capabilities=spec.capabilities, setup_minutes=spec.setup_minutes)
