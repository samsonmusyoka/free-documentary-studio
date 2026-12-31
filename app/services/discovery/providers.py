import html
import re

import httpx

from ...config import settings
from ...schemas import Candidate
from .base import SearchProvider
from .licensing import verify_candidate


def clean_html(value: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", value or "")).strip()


def quality_tier(width: int | None, height: int | None) -> str:
    if not width or not height:
        return "unknown"
    if width >= 3840 or height >= 2160:
        return "native_4k_or_higher"
    if width >= 1920 or height >= 1080:
        return "full_hd"
    return "below_full_hd"


class WikimediaProvider(SearchProvider):
    name = "wikimedia"
    source_website = "https://commons.wikimedia.org/"

    async def search(self, query: str, limit: int) -> list[Candidate]:
        params = {
            "action": "query",
            "generator": "search",
            "gsrsearch": f"{query} filetype:video",
            "gsrnamespace": 6,
            "gsrlimit": min(limit, 50),
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "format": "json",
        }
        async with httpx.AsyncClient(
            headers={"User-Agent": settings.user_agent}, timeout=30
        ) as client:
            response = await client.get(f"{self.source_website}w/api.php", params=params)
            response.raise_for_status()
            pages = response.json().get("query", {}).get("pages", {})
        candidates = []
        for page in sorted(pages.values(), key=lambda p: p.get("index", 0)):
            info = (page.get("imageinfo") or [{}])[0]
            if not info.get("mime", "").startswith("video/"):
                continue
            metadata = info.get("extmetadata", {})
            get = lambda key, metadata=metadata: clean_html(
                metadata.get(key, {}).get("value", "")
            )
            candidate = Candidate(
                provider=self.name,
                source_website=self.source_website,
                original_media_url=info.get("url", ""),
                source_page_url=info.get("descriptionurl", ""),
                title=page.get("title", ""),
                creator=get("Artist"),
                license_name=get("LicenseShortName"),
                license_url=get("LicenseUrl"),
                attribution=get("Credit") or get("Attribution"),
                width=info.get("width"),
                height=info.get("height"),
                duration_seconds=info.get("duration"),
            )
            candidate.quality_tier = quality_tier(candidate.width, candidate.height)
            candidates.append(verify_candidate(candidate))
        return candidates


class InternetArchiveProvider(SearchProvider):
    name = "archive"
    source_website = "https://archive.org/"

    async def search(self, query: str, limit: int) -> list[Candidate]:
        async with httpx.AsyncClient(
            headers={"User-Agent": settings.user_agent}, timeout=30
        ) as client:
            response = await client.get(
                "https://archive.org/advancedsearch.php",
                params={
                    "q": f'mediatype:movies AND ({query})',
                    "fl[]": ["identifier", "title", "creator", "licenseurl"],
                    "rows": min(limit, 50),
                    "page": 1,
                    "output": "json",
                },
            )
            response.raise_for_status()
            docs = response.json().get("response", {}).get("docs", [])
            candidates = []
            for doc in docs[: min(limit, 12)]:
                identifier = doc.get("identifier")
                if not identifier:
                    continue
                metadata_response = await client.get(
                    f"https://archive.org/metadata/{identifier}"
                )
                metadata_response.raise_for_status()
                metadata = metadata_response.json().get("metadata", {})
                files = metadata_response.json().get("files", [])
                video_files = [
                    f
                    for f in files
                    if f.get("name", "").lower().endswith((".mp4", ".ogv", ".webm"))
                    and not f.get("private")
                ]
                if not video_files:
                    continue
                media = max(video_files, key=lambda f: int(f.get("size") or 0))
                creator = metadata.get("creator") or doc.get("creator") or ""
                if isinstance(creator, list):
                    creator = ", ".join(creator)
                license_url = metadata.get("licenseurl") or doc.get("licenseurl") or ""
                candidate = Candidate(
                    provider=self.name,
                    source_website=self.source_website,
                    original_media_url=f"https://archive.org/download/{identifier}/{media['name']}",
                    source_page_url=f"https://archive.org/details/{identifier}",
                    title=str(metadata.get("title") or doc.get("title") or identifier),
                    creator=str(creator),
                    license_name=license_url,
                    license_url=license_url,
                    attribution=f"{metadata.get('title') or identifier} via Internet Archive",
                )
                candidates.append(verify_candidate(candidate))
            return candidates


class OpenverseProvider(SearchProvider):
    name = "openverse"
    source_website = "https://openverse.org/"

    async def search(self, query: str, limit: int) -> list[Candidate]:
        candidates = []
        async with httpx.AsyncClient(
            headers={"User-Agent": settings.user_agent}, timeout=30
        ) as client:
            for media_type in ("image", "audio"):
                response = await client.get(
                    f"https://api.openverse.org/v1/{media_type}s/",
                    params={
                        "q": query,
                        "license_type": "commercial",
                        "page_size": min(limit, 50),
                        "mature": "false",
                    },
                )
                response.raise_for_status()
                for item in response.json().get("results", []):
                    candidate = Candidate(
                        provider=self.name,
                        source_website=item.get("source") or self.source_website,
                        original_media_url=item.get("url") or "",
                        source_page_url=item.get("foreign_landing_url") or "",
                        title=item.get("title") or "",
                        creator=item.get("creator") or "",
                        license_name=f"{item.get('license')} {item.get('license_version')}",
                        license_url=item.get("license_url") or "",
                        attribution=item.get("attribution") or "",
                        width=item.get("width"),
                        height=item.get("height"),
                        notes=f"Openverse {media_type}; not video footage.",
                    )
                    candidate.quality_tier = quality_tier(candidate.width, candidate.height)
                    candidates.append(verify_candidate(candidate))
        return candidates


class PixabayProvider(SearchProvider):
    name = "pixabay"
    source_website = "https://pixabay.com/videos/"

    async def search(self, query: str, limit: int) -> list[Candidate]:
        if not settings.pixabay_api_key:
            return self.unavailable("PIXABAY_API_KEY is not configured")
        async with httpx.AsyncClient(
            headers={"User-Agent": settings.user_agent}, timeout=30
        ) as client:
            response = await client.get(
                "https://pixabay.com/api/videos/",
                params={
                    "key": settings.pixabay_api_key,
                    "q": query,
                    "per_page": min(max(limit * 2, 3), 200),
                    "safesearch": "true",
                },
            )
            response.raise_for_status()
            hits = response.json().get("hits", [])
        candidates = []
        for hit in hits:
            variants = hit.get("videos", {})
            if not variants:
                continue
            best = max(
                variants.values(),
                key=lambda v: int(v.get("width") or 0) * int(v.get("height") or 0),
            )
            candidate = Candidate(
                provider=self.name,
                source_website=self.source_website,
                original_media_url=best.get("url", ""),
                source_page_url=hit.get("pageURL", ""),
                title=hit.get("tags", ""),
                creator=hit.get("user", ""),
                license_name="Pixabay Content License",
                license_url="https://pixabay.com/service/license-summary/",
                attribution=f"{hit.get('tags', '')} by {hit.get('user', '')} on Pixabay",
                width=best.get("width"),
                height=best.get("height"),
                duration_seconds=hit.get("duration"),
            )
            candidate.quality_tier = quality_tier(candidate.width, candidate.height)
            candidates.append(verify_candidate(candidate))
            if len(candidates) >= limit:
                break
        return candidates


class PexelsProvider(SearchProvider):
    name = "pexels"
    source_website = "https://www.pexels.com/videos/"

    async def search(self, query: str, limit: int) -> list[Candidate]:
        if not settings.pexels_api_key:
            return self.unavailable("PEXELS_API_KEY is not configured")
        async with httpx.AsyncClient(
            headers={
                "Authorization": settings.pexels_api_key,
                "User-Agent": settings.user_agent,
            },
            timeout=30,
        ) as client:
            response = await client.get(
                "https://api.pexels.com/videos/search",
                params={"query": query, "per_page": min(limit, 80)},
            )
            response.raise_for_status()
            hits = response.json().get("videos", [])
        candidates = []
        for hit in hits:
            files = hit.get("video_files", [])
            if not files:
                continue
            best = max(
                files,
                key=lambda f: int(f.get("width") or 0) * int(f.get("height") or 0),
            )
            candidate = Candidate(
                provider=self.name,
                source_website=self.source_website,
                original_media_url=best.get("link", ""),
                source_page_url=hit.get("url", ""),
                title=hit.get("url", "Pexels video").rstrip("/").split("/")[-1].replace("-", " "),
                creator=hit.get("user", {}).get("name", ""),
                license_name="Pexels License",
                license_url="https://www.pexels.com/license/",
                attribution=f"Video by {hit.get('user', {}).get('name', '')} on Pexels",
                width=best.get("width"),
                height=best.get("height"),
                duration_seconds=hit.get("duration"),
            )
            candidate.quality_tier = quality_tier(candidate.width, candidate.height)
            candidates.append(verify_candidate(candidate))
        return candidates


class BrowserAssistedProvider(SearchProvider):
    """A transparent fallback for sites without a supported public media API."""

    search_url = ""

    async def search(self, query: str, limit: int) -> list[Candidate]:
        from urllib.parse import quote_plus

        return self.unavailable(
            f"No supported public API; review the free search manually: "
            f"{self.search_url.format(query=quote_plus(query))}"
        )


class MixkitProvider(BrowserAssistedProvider):
    name = "mixkit"
    source_website = "https://mixkit.co/free-stock-video/"
    search_url = source_website + "?q={query}"


class VidevoProvider(BrowserAssistedProvider):
    name = "videvo"
    source_website = "https://www.videvo.net/"
    search_url = "https://www.videvo.net/search/{query}/"
