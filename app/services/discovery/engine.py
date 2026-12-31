import asyncio
from collections import OrderedDict

import httpx

from ...schemas import Candidate, SearchRequest, SearchResponse
from .providers import (
    InternetArchiveProvider,
    MixkitProvider,
    OpenverseProvider,
    PexelsProvider,
    PixabayProvider,
    VidevoProvider,
    WikimediaProvider,
)

PROVIDERS = (
    PixabayProvider(),
    PexelsProvider(),
    WikimediaProvider(),
    InternetArchiveProvider(),
    MixkitProvider(),
    VidevoProvider(),
    OpenverseProvider(),
)


def expand_semantic_query(query: str) -> list[str]:
    """Conservative local query expansion; no paid inference is involved."""
    normalized = query.strip().lower()
    themes = {
        "south sudan": ["South Sudan landscape", "Juba city aerial", "East African landscapes"],
        "juba": ["Juba city aerial", "South Sudan capital", "East African city"],
        "refugee": ["refugee camp", "humanitarian aid", "displaced community"],
        "history": ["historical archival footage", "independence celebrations", "military history"],
        "independence": ["independence celebrations", "national celebration", "historic ceremony"],
    }
    expansions = []
    for key, values in themes.items():
        if key in normalized:
            expansions.extend(values)
    return list(dict.fromkeys([query.strip(), *expansions]))


class DiscoveryEngine:
    def __init__(self, providers=PROVIDERS):
        self.providers = providers

    async def search(self, request: SearchRequest) -> SearchResponse:
        requested = {name.lower() for name in request.providers} if request.providers else None
        providers = [p for p in self.providers if requested is None or p.name in requested]
        status: dict[str, str] = {}

        async def run(provider):
            try:
                results = await asyncio.wait_for(
                    provider.search(request.query, request.per_provider), timeout=45
                )
                provider_status = provider.status_message()
                status[provider.name] = (
                    provider_status
                    if provider_status != "available"
                    else f"ok ({len(results)} candidates)"
                )
                return results
            except httpx.HTTPStatusError as exc:
                status[provider.name] = f"HTTP {exc.response.status_code}"
            except httpx.RequestError as exc:
                status[provider.name] = f"Network unavailable: {type(exc).__name__}"
            except Exception as exc:  # noqa: BLE001 - isolate each provider failure
                status[provider.name] = f"Unavailable: {type(exc).__name__}"
            return []

        batches = await asyncio.gather(*(run(provider) for provider in providers))
        unique: OrderedDict[str, Candidate] = OrderedDict()
        for batch in batches:
            for candidate in batch:
                if not candidate.original_media_url:
                    continue
                if not candidate.license_verified:
                    continue
                if (
                    not request.include_vertical
                    and candidate.height
                    and candidate.width
                    and candidate.height > candidate.width
                ):
                    continue
                unique.setdefault(candidate.original_media_url, candidate)

        candidates = list(unique.values())
        quality_order = {
            "native_4k_or_higher": 0,
            "full_hd": 1,
            "below_full_hd": 2,
            "unknown": 3,
        }
        candidates.sort(
            key=lambda c: (
                quality_order.get(c.quality_tier, 9),
                -((c.width or 0) * (c.height or 0)),
            )
        )
        for provider in providers:
            if provider.name not in status:
                status[provider.name] = "No verified reusable candidates"
        return SearchResponse(query=request.query, candidates=candidates, provider_status=status)


discovery_engine = DiscoveryEngine()
