import pytest

from app.policy import PAID_SERVICE_MESSAGE, FreeOnlyViolation, PaidServiceRequired, refuse_paid
from app.schemas import Candidate
from app.services.discovery.licensing import (
    is_reusable_license,
    normalize_license,
    require_downloadable,
)


def test_paid_services_are_refused_with_required_message():
    with pytest.raises(PaidServiceRequired) as error:
        refuse_paid("cloud render")
    assert PAID_SERVICE_MESSAGE in str(error.value)


@pytest.mark.parametrize(
    ("name", "url", "expected"),
    [
        ("CC BY 4.0", "", True),
        ("CC BY-ND 4.0", "", False),
        ("Editorial use only", "", False),
        ("Premium stock", "", False),
        ("Unknown", "", False),
        ("Pixabay Content License", "https://pixabay.com/service/license-summary/", True),
        ("Mixkit Free License", "https://mixkit.co/license/", True),
        ("", "https://creativecommons.org/licenses/by-sa/4.0/", True),
    ],
)
def test_license_allowlist(name, url, expected):
    assert is_reusable_license(name, url) is expected


def test_license_normalization():
    assert normalize_license("", "https://creativecommons.org/licenses/by/4.0/") == "CC BY 4.0"


def _candidate(**updates):
    values = {
        "provider": "test",
        "source_website": "https://example.org/",
        "original_media_url": "https://example.org/video.mp4",
        "license_name": "CC BY 4.0",
        "license_verified": True,
    }
    values.update(updates)
    return Candidate(**values)


def test_download_requires_explicit_confirmation():
    with pytest.raises(FreeOnlyViolation):
        require_downloadable(_candidate(), confirmed=False)


def test_download_rejects_unverified_license():
    with pytest.raises(FreeOnlyViolation):
        require_downloadable(_candidate(license_verified=False), confirmed=True)


def test_download_rejects_non_https_media():
    with pytest.raises(FreeOnlyViolation):
        require_downloadable(
            _candidate(original_media_url="http://example.org/video.mp4"), confirmed=True
        )
