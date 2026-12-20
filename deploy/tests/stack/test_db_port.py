"""[ops] With the default .env the DB port is closed; the LAN bind is opt-in (US-34)."""

import json
import subprocess
from pathlib import Path
from typing import Any

from .conftest import ROOT, Stack, evaluate_compose


def config(env_file: Path) -> dict[str, Any]:
    """The compose model `just up` would run with `env_file` as deploy/.env."""
    compose = evaluate_compose({"PDAM_ENV_FILE": str(env_file)})
    output = subprocess.run(
        [*compose, "config", "--format", "json"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    model: dict[str, Any] = json.loads(output)
    return model


def published(model: dict[str, Any]) -> dict[str, list[Any]]:
    return {name: svc["ports"] for name, svc in model["services"].items() if svc.get("ports")}


def test_default_env_publishes_only_the_proxy() -> None:
    model = config(ROOT / "deploy" / ".env.example")

    assert set(published(model)) == {"proxy"}


def test_lan_bind_publishes_the_db_on_the_lan_address_only(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        (ROOT / "deploy" / ".env.example").read_text()
        + "DB_BIND=192.168.1.10\nDB_LAN_CIDR=192.168.1.0/24\n"
    )

    ports = published(config(env_file))["db"]

    assert [(port["host_ip"], port["target"]) for port in ports] == [("192.168.1.10", 5432)]


def test_running_db_has_no_host_port(stack: Stack) -> None:
    container = stack.compose_run("ps", "-q", "db")
    bindings = subprocess.run(
        ["docker", "inspect", "--format", "{{json .HostConfig.PortBindings}}", container],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()

    assert bindings in {"{}", "null"}


def test_tcp_logins_need_scram_and_come_only_from_the_stack(stack: Stack) -> None:
    rules = stack.sql(
        "SELECT type, auth_method, address FROM pg_hba_file_rules WHERE error IS NULL"
    ).splitlines()

    host_rules = [rule.split("|") for rule in rules if rule.startswith("host")]
    assert host_rules
    assert {method for _, method, _ in host_rules} == {"scram-sha-256"}
    assert not {"all", "0.0.0.0", "::"} & {address for _, _, address in host_rules}
