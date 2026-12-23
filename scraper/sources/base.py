from abc import ABC, abstractmethod
from typing import Any, Dict, List

from scraper.models import Listing


class BaseSource(ABC):
    @abstractmethod
    def fetch_listings(self) -> List[Listing]:
        ...

    def fetch_utilities(self, url: str) -> Dict[str, Any]:
        return {}
