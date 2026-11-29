"""OpenAPI-driven Equivalence Partitioning (EP) & 3-point BVA test data generator.

Reads an OpenAPI 3.x YAML/JSON specification and derives:
  - Equivalence partitions (valid & invalid classes) per parameter and requestBody property
  - 3-point Boundary Value Analysis (min-1, min, min+1 and max-1, max, max+1)
Outputs deterministic JSON consumed directly by tests/team/api/.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import yaml


def resolve_schema(spec: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    """Resolve local $ref schemas."""
    if "$ref" in schema:
        ref_path = schema["$ref"]
        parts = ref_path.lstrip("#/").split("/")
        node: Any = spec
        for part in parts:
            node = node[part]
        return resolve_schema(spec, node)
    return schema


def generate_integer_ep_bva(name: str, schema: dict[str, Any], required: bool) -> dict[str, Any]:
    """Generate EP classes and 3-point BVA values for an integer field."""
    has_min = "minimum" in schema or "exclusiveMinimum" in schema
    has_max = "maximum" in schema or "exclusiveMaximum" in schema

    if "exclusiveMinimum" in schema:
        low = int(schema["exclusiveMinimum"]) + 1
    elif "minimum" in schema:
        low = int(schema["minimum"])
    else:
        low = 1

    if "exclusiveMaximum" in schema:
        high = int(schema["exclusiveMaximum"]) - 1
    elif "maximum" in schema:
        high = int(schema["maximum"])
    else:
        high = 1000

    nullable = bool(schema.get("nullable", False))
    mid = (low + high) // 2

    bva_points = [
        {"label": "below_min", "value": low - 1, "valid": False, "reason": f"< minimum ({low})"},
        {"label": "at_min", "value": low, "valid": True, "reason": f"== minimum ({low})"},
        {
            "label": "above_min",
            "value": low + 1,
            "valid": (low + 1) <= high,
            "reason": f"minimum + 1 ({low + 1})",
        },
        {
            "label": "below_max",
            "value": high - 1,
            "valid": (high - 1) >= low,
            "reason": f"maximum - 1 ({high - 1})",
        },
        {"label": "at_max", "value": high, "valid": True, "reason": f"== maximum ({high})"},
        {"label": "above_max", "value": high + 1, "valid": False, "reason": f"> maximum ({high})"},
    ]

    ep_classes: list[dict[str, Any]] = [
        {
            "partition": "valid_in_range",
            "valid": True,
            "sample": mid if low <= mid <= high else low,
        },
        {"partition": "invalid_below_min", "valid": False, "sample": low - 1},
        {"partition": "invalid_above_max", "valid": False, "sample": high + 1},
        {"partition": "invalid_type_string", "valid": False, "sample": "not_an_int"},
    ]
    if nullable:
        ep_classes.append({"partition": "valid_null", "valid": True, "sample": None})
    elif required:
        ep_classes.append({"partition": "invalid_null", "valid": False, "sample": None})

    return {
        "field": name,
        "type": "integer",
        "required": required,
        "nullable": nullable,
        "constraints": {"minimum": low if has_min else None, "maximum": high if has_max else None},
        "equivalence_partitions": ep_classes,
        "bva_3point": bva_points,
    }


def generate_enum_ep(name: str, schema: dict[str, Any], required: bool) -> dict[str, Any]:
    """Generate EP classes for enum / string fields."""
    values = list(schema.get("enum", []))
    ep_classes: list[dict[str, Any]] = [
        {"partition": f"valid_enum_{v}", "valid": True, "sample": v} for v in values
    ]
    ep_classes.append(
        {"partition": "invalid_enum_unknown", "valid": False, "sample": "invalid_status"}
    )
    return {
        "field": name,
        "type": schema.get("type", "string"),
        "required": required,
        "constraints": {"enum": values},
        "equivalence_partitions": ep_classes,
        "bva_3point": [],
    }


def generate_boolean_ep(name: str, required: bool) -> dict[str, Any]:
    """Generate EP classes for boolean fields."""
    return {
        "field": name,
        "type": "boolean",
        "required": required,
        "constraints": {},
        "equivalence_partitions": [
            {"partition": "valid_true", "valid": True, "sample": True},
            {"partition": "valid_false", "valid": True, "sample": False},
            {"partition": "invalid_type", "valid": False, "sample": "not_a_bool"},
        ],
        "bva_3point": [],
    }


def analyze_field(
    spec: dict[str, Any], name: str, schema: dict[str, Any], required: bool
) -> dict[str, Any]:
    resolved = resolve_schema(spec, schema)
    ftype = resolved.get("type", "string")
    if "enum" in resolved:
        return generate_enum_ep(name, resolved, required)
    if ftype == "integer":
        return generate_integer_ep_bva(name, resolved, required)
    if ftype == "boolean":
        return generate_boolean_ep(name, required)
    return {
        "field": name,
        "type": ftype,
        "required": required,
        "constraints": {},
        "equivalence_partitions": [
            {"partition": "valid_string", "valid": True, "sample": "sample"},
            {"partition": "invalid_empty", "valid": False, "sample": ""},
        ],
        "bva_3point": [],
    }


def generate_from_openapi(spec: dict[str, Any]) -> dict[str, Any]:
    """Walk all paths and HTTP methods in the OpenAPI spec."""
    endpoints: list[dict[str, Any]] = []
    for path, methods in spec.get("paths", {}).items():
        for method, op in methods.items():
            if method.lower() not in {"get", "post", "put", "patch", "delete"}:
                continue
            inputs: list[dict[str, Any]] = []
            for param in op.get("parameters", []):
                entry = analyze_field(
                    spec,
                    param["name"],
                    param.get("schema", {}),
                    bool(param.get("required", False)),
                )
                entry["location"] = param["in"]
                inputs.append(entry)

            rb = op.get("requestBody", {})
            json_schema = rb.get("content", {}).get("application/json", {}).get("schema")
            if json_schema:
                resolved_body = resolve_schema(spec, json_schema)
                req_fields = set(resolved_body.get("required", []))
                for prop_name, prop_schema in resolved_body.get("properties", {}).items():
                    entry = analyze_field(spec, prop_name, prop_schema, prop_name in req_fields)
                    entry["location"] = "body"
                    inputs.append(entry)

            endpoints.append(
                {
                    "operation_id": op.get("operationId", f"{method}_{path}"),
                    "method": method.upper(),
                    "path": path,
                    "inputs": inputs,
                }
            )

    return {
        "spec_title": spec.get("info", {}).get("title"),
        "spec_version": spec.get("info", {}).get("version"),
        "endpoints": endpoints,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate EP and 3-point BVA data from OpenAPI.")
    parser.add_argument("--spec", required=True, type=Path, help="Path to OpenAPI YAML/JSON file.")
    parser.add_argument("--out", required=True, type=Path, help="Output JSON path.")
    args = parser.parse_args()

    raw = args.spec.read_text(encoding="utf-8")
    spec = yaml.safe_load(raw)
    result = generate_from_openapi(spec)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"Generated {len(result['endpoints'])} endpoint datasets -> {args.out}")


if __name__ == "__main__":
    main()
