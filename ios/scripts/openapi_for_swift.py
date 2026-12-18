"""Rewrites api/openapi.yaml into a form swift-openapi-generator fully supports.

FastAPI writes a nullable field as ``anyOf: [T, {type: "null"}]``. The generator doesn't support
the "null" type and leaves the whole field out, with only a warning. This turns the field into a
plain, optional ``T``, which Swift reads as ``T?``: nil for both a null and a missing value.

Run by generate-api.sh. Prints JSON, which the generator also accepts.
"""

import json
import sys
from pathlib import Path

import yaml


def unwrap_nullable(schema: dict) -> bool:
    """Turn ``schema`` from "T or null" into T, in place. False if it isn't nullable."""
    options = schema.get("anyOf", [])
    not_null = [option for option in options if option.get("type") != "null"]
    if len(options) != 2 or len(not_null) != 1:
        return False
    del schema["anyOf"]
    schema.update(not_null[0])
    return True


def rewrite(node: object) -> None:
    if isinstance(node, dict):
        properties = node.get("properties")
        if isinstance(properties, dict):
            optional = {name for name, schema in properties.items() if unwrap_nullable(schema)}
            if "required" in node:
                node["required"] = [name for name in node["required"] if name not in optional]
        for child in node.values():
            rewrite(child)
    elif isinstance(node, list):
        for child in node:
            rewrite(child)


spec = yaml.safe_load(Path(sys.argv[1]).read_text())
rewrite(spec)
json.dump(spec, sys.stdout, ensure_ascii=False, indent=2)
