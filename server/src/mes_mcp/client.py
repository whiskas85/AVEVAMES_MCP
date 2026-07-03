from typing import Any

import httpx

from .auth import AimTokenClient
from .config import Config


class MesApiError(Exception):
    def __init__(self, status_code: int, url: str, body: str):
        self.status_code = status_code
        self.url = url
        self.body = body
        super().__init__(f"MES Web API call to {url} failed with status {status_code}: {body}")


class MesWebApiClient:
    """Thin authenticated HTTP client for the MES Web API V3."""

    def __init__(self, config: Config, token_client: AimTokenClient):
        self._config = config
        self._tokens = token_client

    async def request(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, Any] | None = None,
        json_body: Any = None,
        trans_id: str | None = None,
        tz_id: str | None = None,
    ) -> httpx.Response:
        if not path.startswith("/"):
            path = "/" + path
        url = self._config.base_url + path

        headers: dict[str, str] = {}
        if trans_id:
            headers["trans_id"] = trans_id
        effective_tz = tz_id or self._config.default_tz_id
        if effective_tz:
            headers["tz_id"] = effective_tz

        # Query params must be strings per the Web API's documented behavior.
        str_query = {k: str(v) for k, v in (query or {}).items() if v is not None}

        for attempt in range(2):
            token = await self._tokens.get_token(force_refresh=(attempt == 1))
            headers["Authorization"] = f"Bearer {token}"

            async with httpx.AsyncClient(verify=self._config.verify_ssl, timeout=60.0) as client:
                response = await client.request(
                    method,
                    url,
                    params=str_query,
                    json=json_body,
                    headers=headers,
                )

            if response.status_code == 401 and attempt == 0:
                continue
            return response

        return response  # pragma: no cover - unreachable, satisfies type checkers

    async def call(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, Any] | None = None,
        json_body: Any = None,
        trans_id: str | None = None,
        tz_id: str | None = None,
    ) -> Any:
        response = await self.request(
            method, path, query=query, json_body=json_body, trans_id=trans_id, tz_id=tz_id
        )
        if response.status_code >= 400:
            raise MesApiError(response.status_code, str(response.url), response.text)
        if response.status_code == 204 or not response.content:
            return None
        try:
            return response.json()
        except ValueError:
            return response.text
