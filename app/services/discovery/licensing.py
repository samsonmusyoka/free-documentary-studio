import re
from urllib.parse import urlparse

from ...policy import FreeOnlyViolation
from ...schemas import Candidate

REUSABLE_LICENSES = {
    "cc0": "CC0 1.0",
    "cc0 1.0": "CC0 1.0",
    "public domain": "Public Domain",
    "pdm": "Public Domain Mark",
    "pixabay content license": "Pixabay Content License",
    "pexels license": "Pexels License",
    "mixkit free license": "Mixkit Stock Video Free License",
    "mixkit stock video free license": "Mixkit Stock Video Free License",
    "cc by 4.0": "CC BY 4.0",
    "cc by-sa 4.0": "CC BY-SA 4.0",
    "cc by 3.0": "CC BY 3.0",
    "cc by-sa 3.0": "CC BY-SA 3.0",
    "by 4.0": "CC BY 4.0",
    "by-sa 4.0": "CC BY-SA 4.0",
    "by 3.0": "CC BY 3.0",
    "by-sa 3.0": "CC BY-SA 3.0",
}

BLOCKED_TERMS = (
    "editorial",
    "noncommercial",
    "non-commercial",
    "no-derivatives",
    "nd",
    "premium",
    "restricted",
    "watermark",
    "all rights reserved",
)


def normalize_license(name: str, url: str = "") -> str:
    value = f"{name} {url}".lower().strip()
    creative_commons = re.search(r"licenses?/(by(?:-sa)?)/(\d\.\d)", value)
    if creative_commons and creative_commons.group(2) in {"3.0", "4.0"}:
        license_type = creative_commons.group(1).upper()
        return f"CC {license_type} {creative_commons.group(2)}"
    if "creativecommons.org/publicdomain/zero" in value:
        return "CC0 1.0"
    for key, label in REUSABLE_LICENSES.items():
        if key in value:
            return label
    return name.strip() or "Unknown"


def is_reusable_license(name: str, url: str = "") -> bool:
    value = f"{name} {url}".lower()
    if any(term in value for term in BLOCKED_TERMS if term != "nd"):
        return False
    if re.search(r"\bnd\b", value):
        return False
    creative_commons = re.search(r"licenses?/(by(?:-sa)?)/(\d\.\d)", value)
    if creative_commons and creative_commons.group(2) in {"3.0", "4.0"}:
        return True
    if "creativecommons.org/publicdomain/zero" in value:
        return True
    return any(key in value for key in REUSABLE_LICENSES)


def verify_candidate(candidate: Candidate) -> Candidate:
    candidate.license_name = normalize_license(candidate.license_name, candidate.license_url)
    candidate.license_verified = is_reusable_license(candidate.license_name, candidate.license_url)
    if not candidate.license_verified:
        candidate.notes = (candidate.notes + " License is not verified as reusable.").strip()
    elif candidate.license_name.startswith("CC BY"):
        candidate.attribution = candidate.attribution or (
            f"{candidate.title} — {candidate.creator or 'Unknown creator'} "
            f"({candidate.license_name}) via {candidate.source_website}"
        )
    return candidate


def require_downloadable(candidate: Candidate, confirmed: bool) -> None:
    if not confirmed:
        raise FreeOnlyViolation("Explicit per-asset license confirmation is required")
    if not candidate.license_verified or not is_reusable_license(
        candidate.license_name, candidate.license_url
    ):
        raise FreeOnlyViolation("Asset license is not verified as legally reusable")
    if not candidate.original_media_url.startswith("https://"):
        raise FreeOnlyViolation("Only direct HTTPS media URLs are supported")
    host = (urlparse(candidate.original_media_url).hostname or "").lower()
    if not host or any(word in host for word in ("premium", "watermark", "shutterstock", "adobe")):
        raise FreeOnlyViolation("Premium or watermarked media URLs are not permitted")
    if candidate.title and re.search(r"\b(premium|watermarked)\b", candidate.title, re.IGNORECASE):
        raise FreeOnlyViolation("Premium or watermarked media is not permitted")
