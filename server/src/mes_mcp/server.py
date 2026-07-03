import re
from typing import Any

from mcp.server.fastmcp import FastMCP

from . import reference
from .auth import AimTokenClient
from .client import MesApiError, MesWebApiClient
from .config import load_config

mcp = FastMCP("mes-web-api")

_config = load_config()
_token_client = AimTokenClient(_config)
_client = MesWebApiClient(_config, _token_client)

_PATH_PARAM_RE = re.compile(r"\{(\w+)\}")


def _fill_path_params(path: str, params: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Substitute {placeholders} in the operation path from params, returning the
    resolved path and the remaining params to send as the query string."""
    remaining = dict(params)
    for match in _PATH_PARAM_RE.findall(path):
        key = next((k for k in remaining if k.lower() == match.lower()), None)
        if key is None:
            raise ValueError(
                f"Endpoint path requires a '{match}' value; pass it in the query argument."
            )
        path = path.replace("{" + match + "}", str(remaining.pop(key)))
    return path, remaining


@mcp.tool()
def list_endpoints(search: str = "", method: str = "", resource: str = "") -> list[dict[str, Any]]:
    """List MES Web API V3 operations, optionally filtered.

    Args:
        search: Case-insensitive substring matched against the operation name,
            description, and URL path.
        method: Restrict to one HTTP verb: GET, POST, PUT, or DELETE.
        resource: Restrict to one resource group, e.g. "Entity", "Jobs", "Production",
            "Sample", "UtilReason". Use list_resources to see all available groups.

    Returns a compact list with name/method/path/resource/description for each
    matching operation. Call describe_endpoint on a specific name for full details
    (parameters, request/response model fields) before calling it.
    """
    return reference.list_endpoints(search=search, method=method, resource=resource)


@mcp.tool()
def list_resources() -> list[str]:
    """List the distinct MES resource groups exposed by the Web API (e.g. Entity, Jobs,
    Production, Sample, UtilReason). Use this to orient before calling list_endpoints
    with a specific resource filter."""
    return reference.list_resources()


@mcp.tool()
def describe_endpoint(name: str) -> dict[str, Any]:
    """Get full documentation for one MES Web API V3 operation by its exact name
    (e.g. "V3_Jobs_Start"), including its HTTP method, URL path, query parameters,
    request headers, and the field-level schema of its request/response body model
    if it has one. Always call this before call_endpoint for an operation you
    haven't used yet, since required fields and exact parameter names matter."""
    try:
        return reference.describe_endpoint(name)
    except KeyError as exc:
        raise ValueError(str(exc)) from exc


@mcp.tool()
def describe_model(name: str) -> dict[str, Any]:
    """Get the field-level schema (name, type, description) of a named MES Web API
    model, e.g. "Mes.WebApi.Models.V3.Prod.Production". Useful when a property in
    another model's schema references a nested model type such as
    "Array[ Mes.WebApi.Models.V3.Quality.SampleCharResults ]" and you need its fields."""
    try:
        return reference.describe_model(name)
    except KeyError as exc:
        raise ValueError(str(exc)) from exc


@mcp.tool()
async def call_endpoint(
    name: str,
    query: dict[str, Any] | None = None,
    body: dict[str, Any] | None = None,
    trans_id: str | None = None,
    tz_id: str | None = None,
) -> Any:
    """Call a live MES Web API V3 operation by its exact name (e.g. "V3_Entity_GetByKey",
    "V3_Production_Post", "V3_Jobs_Start") against the configured MES instance.

    Always call describe_endpoint(name) first if you are not already certain of the
    required query parameters and/or request body fields for this operation.

    Args:
        name: The exact operation name as returned by list_endpoints/describe_endpoint.
        query: Query-string parameters (e.g. {"entId": 42}). Used for GET/DELETE
            filters and key lookups, and for any parameters documented alongside a
            POST/PUT operation. Values are sent as strings per the Web API's contract.
        body: JSON request body for POST/PUT operations that take one (see
            describe_endpoint's request_model_schema for the expected fields).
        trans_id: Optional transaction ID to include this call in a multi-call
            transaction started via V3_Transaction_Post.
        tz_id: Optional Microsoft time zone ID applied to datetime parameters/results
            for this call. Defaults to MES_DEFAULT_TZ_ID from config, or UTC.

    Returns the parsed JSON response body, or null for a 204 No Content response.
    Raises an error with the MES-reported status code and message on failure (4xx/5xx).
    """
    try:
        op = reference.describe_endpoint(name)
    except KeyError as exc:
        raise ValueError(str(exc)) from exc

    path, remaining_query = _fill_path_params(op["path"], query or {})

    try:
        return await _client.call(
            op["method"],
            path,
            query=remaining_query,
            json_body=body,
            trans_id=trans_id,
            tz_id=tz_id,
        )
    except MesApiError as exc:
        raise ValueError(str(exc)) from exc
