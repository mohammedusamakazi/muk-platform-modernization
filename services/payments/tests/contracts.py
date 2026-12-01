"""Helpers for contract tests against /contracts/events (JSON Schema)."""

import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

CONTRACTS = next(
    p / "contracts" / "events"
    for p in Path(__file__).resolve().parents
    if (p / "contracts" / "events").is_dir()
)


def assert_matches_contract(event: dict, name: str) -> None:
    schema = json.loads((CONTRACTS / f"{name}.schema.json").read_text())
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(event)


def example(name: str) -> dict:
    return json.loads((CONTRACTS / "examples" / f"{name}.json").read_text())
