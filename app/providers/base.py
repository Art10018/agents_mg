"""Base provider with retry and cost tracking."""

import time
from abc import ABC
from uuid import UUID

import httpx
import structlog

logger = structlog.get_logger(__name__)


class BaseProvider(ABC):
    provider_name: str = "base"

    def __init__(self, api_key: str = "", timeout: float = 30.0):
        self.api_key = api_key
        self.timeout = timeout

    async def _request(
        self,
        method: str,
        url: str,
        run_id: UUID | None = None,
        **kwargs,
    ) -> httpx.Response:
        start = time.monotonic()
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.request(method, url, **kwargs)
        latency_ms = int((time.monotonic() - start) * 1000)
        logger.info(
            "provider_request",
            provider=self.provider_name,
            url=url,
            status=response.status_code,
            latency_ms=latency_ms,
            run_id=str(run_id) if run_id else None,
        )
        response.raise_for_status()
        return response
