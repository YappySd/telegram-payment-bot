"""Тонкая обёртка над aiohttp: её легко подменить в тестах."""

from __future__ import annotations

from typing import Any, Protocol

import aiohttp


class HttpClient(Protocol):
    async def get_json(self, url: str, headers: dict[str, str] | None = None) -> dict[str, Any]: ...

    async def post_json(
        self, url: str, payload: dict[str, Any], headers: dict[str, str] | None = None
    ) -> dict[str, Any]: ...

    async def post_form(self, url: str, form: dict[str, str]) -> dict[str, Any]: ...


class AiohttpClient:
    def __init__(self, timeout: float = 15) -> None:
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        self._session: aiohttp.ClientSession | None = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=self._timeout)
        return self._session

    async def get_json(self, url: str, headers: dict[str, str] | None = None) -> dict[str, Any]:
        session = await self._get_session()
        async with session.get(url, headers=headers) as resp:
            resp.raise_for_status()
            return await resp.json(content_type=None)

    async def post_json(
        self, url: str, payload: dict[str, Any], headers: dict[str, str] | None = None
    ) -> dict[str, Any]:
        session = await self._get_session()
        async with session.post(url, json=payload, headers=headers) as resp:
            resp.raise_for_status()
            return await resp.json(content_type=None)

    async def post_form(self, url: str, form: dict[str, str]) -> dict[str, Any]:
        session = await self._get_session()
        async with session.post(url, data=form) as resp:
            resp.raise_for_status()
            return await resp.json(content_type=None)

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()
