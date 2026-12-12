"""HTTP GET for metadata APIs: fixed host, no redirects, bounded size, rate limited."""

import time

import httpx2

from research_assistant.metadata.base import ProviderError

MAX_BYTES = 5_000_000


class Http:
    def __init__(
        self, base_url: str, min_interval: float, client: httpx2.Client | None = None
    ) -> None:
        self._client = client or httpx2.Client(
            timeout=30, follow_redirects=False, headers={"User-Agent": "research-assistant"}
        )
        self._base_url = base_url
        self._min_interval = min_interval
        self._last_request = 0.0

    def get(self, path: str, params: dict | None = None) -> bytes | None:
        """The response body, or None when the server says not found."""
        time.sleep(max(0.0, self._last_request + self._min_interval - time.monotonic()))
        try:
            with self._client.stream("GET", self._base_url + path, params=params) as response:
                if response.status_code == 404:
                    return None
                if response.status_code != 200:
                    raise ProviderError(f"HTTP {response.status_code}")
                body = bytearray()
                for chunk in response.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise ProviderError("response too large")
                return bytes(body)
        except httpx2.HTTPError as error:
            raise ProviderError(type(error).__name__) from None
        finally:
            self._last_request = time.monotonic()
