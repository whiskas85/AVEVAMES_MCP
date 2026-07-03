import time

import httpx

from .config import Config

# Refresh this many seconds before the token's reported expiry to avoid
# racing a request against an about-to-expire token.
EXPIRY_SAFETY_MARGIN_SECONDS = 30


class AimTokenClient:
    """Obtains and caches AIM access tokens via the OAuth2 client_credentials flow."""

    def __init__(self, config: Config):
        self._config = config
        self._token: str | None = None
        self._expires_at: float = 0.0

    async def get_token(self, *, force_refresh: bool = False) -> str:
        if not force_refresh and self._token and time.monotonic() < self._expires_at:
            return self._token

        async with httpx.AsyncClient(verify=self._config.verify_ssl, timeout=30.0) as client:
            response = await client.post(
                self._config.token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self._config.client_id,
                    "client_secret": self._config.client_secret,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        if response.status_code != 200:
            raise RuntimeError(
                f"Failed to obtain AIM access token from {self._config.token_url} "
                f"(status {response.status_code}): {response.text}"
            )

        payload = response.json()
        token = payload.get("access_token")
        if not token:
            raise RuntimeError(f"AIM token response did not contain an access_token: {payload}")

        expires_in = float(payload.get("expires_in", 3600))
        self._token = token
        self._expires_at = time.monotonic() + max(expires_in - EXPIRY_SAFETY_MARGIN_SECONDS, 0)
        return token
