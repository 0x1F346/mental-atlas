"""The local infrastructure is reachable from this machine only (review 2026-12, F-07)."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_every_published_port_is_bound_to_this_machine() -> None:
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    ports = [
        str(port) for service in compose["services"].values() for port in service.get("ports", [])
    ]
    assert ports, "the compose file publishes no port at all"
    # The database's owner role and the object store have fixed, published credentials.
    assert [port for port in ports if not port.startswith("127.0.0.1:")] == []
