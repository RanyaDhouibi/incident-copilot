from dataclasses import dataclass

import yaml

from copilot.rag.ingestion.parsing import ParseError


@dataclass(frozen=True)
class ServiceSpec:
    name: str
    team: str


def parse_services(text: str) -> list[ServiceSpec]:
    """Read the service registry (services.yaml). The tier is not stored for now."""
    data = yaml.safe_load(text)
    if not isinstance(data, dict) or not isinstance(data.get("services"), list):
        raise ParseError("services file must contain a 'services' list")
    specs: list[ServiceSpec] = []
    for item in data["services"]:
        try:
            specs.append(ServiceSpec(name=item["name"], team=item["team"]))
        except (KeyError, TypeError) as exc:
            raise ParseError(f"invalid service entry: {item!r}") from exc
    return specs
