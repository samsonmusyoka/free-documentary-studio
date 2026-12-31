from abc import ABC, abstractmethod

from ...schemas import Candidate


class SearchProvider(ABC):
    name: str
    source_website: str

    @abstractmethod
    async def search(self, query: str, limit: int) -> list[Candidate]:
        """Return legally reusable candidates; never return premium assets."""

    def unavailable(self, reason: str) -> list[Candidate]:
        self.last_status = reason
        return []

    def status_message(self) -> str:
        return getattr(self, "last_status", "available")
