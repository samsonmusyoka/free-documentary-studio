from typing import NoReturn

PAID_SERVICE_MESSAGE = "PAID SERVICE REQUIRED — FREE ALTERNATIVE UNAVAILABLE"


class FreeOnlyViolation(RuntimeError):
    """Raised when a requested operation would require payment."""


class PaidServiceRequired(FreeOnlyViolation):
    pass


def require_free(description: str) -> None:
    """Validate a capability before invoking it.

    The application has no billing, subscription, or paid fallback path. Paid
    integrations must call this guard and then refuse the operation.
    """
    if not description.strip():
        raise ValueError("A capability description is required")


def refuse_paid(service: str) -> NoReturn:
    require_free(service)
    raise PaidServiceRequired(f"{service}: {PAID_SERVICE_MESSAGE}")
