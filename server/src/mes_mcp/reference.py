import json
from functools import lru_cache
from importlib import resources
from typing import Any


@lru_cache(maxsize=1)
def _data() -> dict[str, Any]:
    text = resources.files("mes_mcp.reference_data").joinpath(
        "mes_webapi_v3_reference.json"
    ).read_text(encoding="utf-8")
    return json.loads(text)


def _resource_of(op_name: str) -> str:
    # Operation names follow the pattern V3_<Resource>_<Action>, e.g.
    # V3_ItemInventory_BulkInventoryMove -> resource "ItemInventory".
    parts = op_name.split("_")
    return parts[1] if len(parts) > 1 else op_name


def list_endpoints(search: str = "", method: str = "", resource: str = "") -> list[dict[str, Any]]:
    """Return a compact summary of operations matching the given filters."""
    ops = _data()["operations"]
    search_l = search.lower().strip()
    method_u = method.upper().strip()
    resource_l = resource.lower().strip()

    results = []
    for name, op in ops.items():
        if method_u and op.get("method") != method_u:
            continue
        if resource_l and _resource_of(name).lower() != resource_l:
            continue
        if search_l:
            haystack = " ".join(
                str(op.get(f, "")) for f in ("name", "description", "path")
            ).lower()
            if search_l not in haystack:
                continue
        results.append(
            {
                "name": name,
                "method": op.get("method"),
                "path": op.get("path"),
                "resource": _resource_of(name),
                "description": op.get("description"),
            }
        )
    results.sort(key=lambda r: r["name"])
    return results


def list_resources() -> list[str]:
    """Return the distinct resource groups (e.g. Entity, Jobs, Production, Sample)."""
    ops = _data()["operations"]
    return sorted({_resource_of(name) for name in ops})


def describe_endpoint(name: str) -> dict[str, Any]:
    """Return the full documented shape of one operation, with its request/response
    models expanded one level so the caller can see field names, types, and
    descriptions without a separate lookup."""
    ops = _data()["operations"]
    op = ops.get(name)
    if op is None:
        matches = [n for n in ops if n.lower() == name.lower()]
        if matches:
            op = ops[matches[0]]
            name = matches[0]
        else:
            raise KeyError(
                f"Unknown endpoint '{name}'. Use list_endpoints to search available operations."
            )

    result = dict(op)
    if op.get("request_model"):
        result["request_model_schema"] = describe_model(op["request_model"])
    if op.get("response_model") and op.get("response_model") != op.get("request_model"):
        result["response_model_schema"] = describe_model(op["response_model"])
    return result


def describe_model(name: str) -> dict[str, Any]:
    """Return the documented properties of a named request/response model."""
    models = _data()["models"]
    model = models.get(name)
    if model is None:
        matches = [n for n in models if n.lower() == name.lower() or n.split(".")[-1].lower() == name.lower()]
        if matches:
            model = models[matches[0]]
        else:
            raise KeyError(f"Unknown model '{name}'.")
    return model
