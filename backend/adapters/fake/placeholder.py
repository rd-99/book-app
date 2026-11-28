"""Deterministic, schema-valid placeholder data for the fake LLM.

Walks the Pydantic model's JSON Schema and fills every required field with a value derived from
``sha256(seed + field path)``. The same seed always gives the same data, and different fields get
different values, so downstream code sees something more realistic than all-identical strings.
"""

import hashlib
from typing import Any

from pydantic import BaseModel, ValidationError

from adapters.errors import UnsupportedSchemaError

type JSON = Any  # a JSON value: dict, list, str, int, float, bool or None

# Past this depth, lists get their minimum length and optional values are left out, so recursive
# models terminate.
MAX_DEPTH = 8
DEFAULT_INT_RANGE = (0, 100)


def placeholder[T: BaseModel](schema: type[T], seed: str) -> T:
    json_schema = schema.model_json_schema()
    builder = _Builder(seed, json_schema.get("$defs", {}))
    data = builder.value(json_schema, path="$", depth=0)
    try:
        return schema.model_validate(data)
    except ValidationError as error:
        msg = f"Placeholder for {schema.__name__} isn't valid; add a fixture instead: {error}"
        raise UnsupportedSchemaError(msg) from error


class _Builder:
    def __init__(self, seed: str, defs: dict[str, JSON]) -> None:
        self._seed = seed
        self._defs = defs

    def _int(self, path: str) -> int:
        digest = hashlib.sha256(f"{self._seed}|{path}".encode()).digest()
        return int.from_bytes(digest[:8], "big")

    def _resolve(self, node: dict[str, JSON]) -> dict[str, JSON]:
        ref = node.get("$ref")
        if ref is None:
            return node
        prefix = "#/$defs/"
        if not ref.startswith(prefix):
            msg = f"Unsupported $ref {ref!r}"
            raise UnsupportedSchemaError(msg)
        return self._defs[ref.removeprefix(prefix)]

    def value(self, node: dict[str, JSON], path: str, depth: int) -> JSON:
        node = self._resolve(node)
        if "const" in node:
            return node["const"]
        if "enum" in node:
            choices = node["enum"]
            return choices[self._int(path) % len(choices)]
        for key in ("anyOf", "oneOf"):
            if key in node:
                return self._union(node[key], path, depth)
        if "allOf" in node and len(node["allOf"]) == 1:
            return self.value(node["allOf"][0], path, depth)

        kind = node.get("type")
        if isinstance(kind, list):
            kind = next((k for k in kind if k != "null"), "null")
        builders = {
            "object": lambda: self._object(node, path, depth),
            "array": lambda: self._array(node, path, depth),
            "string": lambda: self._string(node, path),
            "integer": lambda: self._integer(node, path),
            "number": lambda: self._number(node, path),
            "boolean": lambda: self._int(path) % 2 == 0,
            "null": lambda: None,
        }
        if kind not in builders:
            msg = f"Unsupported schema node at {path}: {node}"
            raise UnsupportedSchemaError(msg)
        return builders[kind]()

    def _union(self, options: list[JSON], path: str, depth: int) -> JSON:
        # Optional[X] becomes None: always valid, and it's what a model says when it isn't sure.
        if any(self._resolve(option).get("type") == "null" for option in options):
            return None
        return self.value(options[0], path, depth)

    def _object(self, node: dict[str, JSON], path: str, depth: int) -> JSON:
        properties: dict[str, JSON] = node.get("properties", {})
        required = set(node.get("required", []))
        return {
            name: self.value(prop, f"{path}.{name}", depth + 1)
            for name, prop in properties.items()
            if name in required  # optional fields keep their defaults
        }

    def _array(self, node: dict[str, JSON], path: str, depth: int) -> JSON:
        if "prefixItems" in node:  # tuples
            return [
                self.value(item, f"{path}[{index}]", depth + 1)
                for index, item in enumerate(node["prefixItems"])
            ]
        minimum = node.get("minItems", 0)
        maximum = node.get("maxItems")
        # One item by default, so code downstream has something to iterate over.
        count = minimum if depth >= MAX_DEPTH else max(minimum, 1)
        if maximum is not None:
            count = min(count, maximum)
        item_schema = node.get("items", {})
        return [self.value(item_schema, f"{path}[{index}]", depth + 1) for index in range(count)]

    def _string(self, node: dict[str, JSON], path: str) -> str:
        if "pattern" in node:
            msg = f"Can't generate a string matching pattern {node['pattern']!r} at {path}"
            raise UnsupportedSchemaError(msg)
        token = f"{self._int(path):016x}"
        match node.get("format"):
            case "date-time":
                return "2026-01-01T00:00:00Z"
            case "date":
                return "2026-01-01"
            case "uuid":
                return f"{token[:8]}-{token[8:12]}-4{token[13:16]}-8{token[:3]}-{token[4:16]}"
            case None:
                pass
            case other:
                msg = f"Unsupported string format {other!r} at {path}"
                raise UnsupportedSchemaError(msg)
        text = f"fake-{path.rsplit('.', 1)[-1].strip('$[]0123456789') or 'value'}-{token[:8]}"
        min_length = node.get("minLength", 0)
        max_length = node.get("maxLength")
        text = text.ljust(min_length, "x")
        return text if max_length is None else text[:max_length]

    def _bounds(self, node: dict[str, JSON]) -> tuple[float, float]:
        low = node.get("minimum", node.get("exclusiveMinimum"))
        high = node.get("maximum", node.get("exclusiveMaximum"))
        if low is None and high is None:
            return DEFAULT_INT_RANGE
        if low is None:
            low = high - DEFAULT_INT_RANGE[1]
        if high is None:
            high = low + DEFAULT_INT_RANGE[1]
        return low, high

    def _integer(self, node: dict[str, JSON], path: str) -> int:
        low, high = self._bounds(node)
        low_i = int(low) + (1 if "exclusiveMinimum" in node and "minimum" not in node else 0)
        high_i = int(high) - (1 if "exclusiveMaximum" in node and "maximum" not in node else 0)
        if low_i > high_i:
            msg = f"Empty integer range at {path}"
            raise UnsupportedSchemaError(msg)
        return low_i + self._int(path) % (high_i - low_i + 1)

    def _number(self, node: dict[str, JSON], path: str) -> float:
        low, high = self._bounds(node)
        fraction = (self._int(path) % 1000) / 1000  # in [0, 1): never hits an exclusive max
        value = round(low + (high - low) * fraction, 3)
        if "exclusiveMinimum" in node and value <= low:
            value = round(low + (high - low) / 2, 3)
        return value
