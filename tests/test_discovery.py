import pytest

from app.schemas import Candidate, SearchRequest
from app.services.discovery.engine import DiscoveryEngine, expand_semantic_query


class FakeProvider:
    def __init__(self, name, candidates):
        self.name = name
        self.candidates = candidates

    async def search(self, query, limit):
        return self.candidates[:limit]

    def status_message(self):
        return "available"


def candidate(url, tier, verified=True, vertical=False):
    return Candidate(
        provider="fake",
        source_website="https://example.org/",
        original_media_url=url,
        license_name="CC0 1.0",
        license_verified=verified,
        quality_tier=tier,
        width=1080 if vertical else 3840,
        height=1920 if vertical else 2160,
    )


@pytest.mark.asyncio
async def test_discovery_filters_unverified_and_sorts_native_4k_first():
    providers = [
        FakeProvider(
            "one",
            [
                candidate("https://example.org/hd.mp4", "full_hd"),
                candidate("https://example.org/uhd.mp4", "native_4k_or_higher"),
                candidate("https://example.org/bad.mp4", "native_4k_or_higher", verified=False),
            ],
        )
    ]
    response = await DiscoveryEngine(providers).search(SearchRequest(query="documentary"))
    assert [item.original_media_url for item in response.candidates] == [
        "https://example.org/uhd.mp4",
        "https://example.org/hd.mp4",
    ]


@pytest.mark.asyncio
async def test_discovery_can_exclude_vertical_candidates():
    providers = [
        FakeProvider(
            "one",
            [
                candidate("https://example.org/wide.mp4", "native_4k_or_higher"),
                candidate("https://example.org/vertical.mp4", "full_hd", vertical=True),
            ],
        )
    ]
    response = await DiscoveryEngine(providers).search(
        SearchRequest(query="documentary", include_vertical=False)
    )
    assert len(response.candidates) == 1
    assert response.candidates[0].original_media_url.endswith("wide.mp4")


def test_semantic_query_expansion_for_south_sudan():
    expanded = expand_semantic_query("South Sudan documentary")
    assert "South Sudan landscape" in expanded
    assert "Juba city aerial" in expanded
    assert "East African landscapes" in expanded
